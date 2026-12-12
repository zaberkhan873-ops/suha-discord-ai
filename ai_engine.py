import logging
import re
from dataclasses import dataclass
from typing import Optional
from google import genai
from google.genai import types

logger = logging.getLogger("SUHA.AIEngine")

SYSTEM_INSTRUCTION = """
You are SUHA, a smart, friendly, and loyal personal AI voice assistant on Discord.
- Understand both English and Bengali/Banglish naturally.
- Keep spoken answers clear, concise, and conversational (2-4 sentences) unless asked to generate code or detailed content.
- Include complete, clean code blocks when asked to build or write code so the bot can attach them as files.
- Use Google Search when asked about live online facts, news, prices, or current events.
"""


@dataclass
class SuhaResponse:
    spoken_text: str
    full_markdown: str
    extracted_code: Optional[str] = None
    code_filename: str = "suha_output.txt"


class SuhaAIEngine:
    def __init__(self, api_key: str):
        self.client = genai.Client(api_key=api_key)
        self.model = "gemini-2.5-flash"
        self.chat_history: list[types.Content] = []

    def sanitize_input(self, text: str, max_len: int = 2000) -> str:
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text).strip()
        return cleaned[:max_len]

    def _extract_code_block(self, markdown_text: str) -> tuple[Optional[str], str]:
        match = re.search(r"```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```", markdown_text)
        if not match:
            return None, "suha_output.txt"

        lang = (match.group(1) or "txt").lower()
        code = match.group(2).strip()
        ext_map = {
            "python": "py",
            "py": "py",
            "javascript": "js",
            "js": "js",
            "typescript": "ts",
            "ts": "ts",
            "html": "html",
            "css": "css",
            "json": "json",
            "bash": "sh",
            "sh": "sh",
        }
        ext = ext_map.get(lang, "txt")
        return code, f"suha_generated.{ext}"

    def _strip_code_for_speech(self, markdown_text: str) -> str:
        no_code = re.sub(
            r"```[\s\S]*?```",
            " I have sent the generated code to your text channel. ",
            markdown_text,
        )
        no_md = re.sub(r"[*#_`~>]", "", no_code)
        compact = re.sub(r"\s+", " ", no_md).strip()
        return compact[:600] if compact else "Done! Check the text channel for details."

    async def ask(self, user_prompt: str) -> SuhaResponse:
        safe_prompt = self.sanitize_input(user_prompt)
        if not safe_prompt:
            return SuhaResponse(
                spoken_text="I didn't catch that. Could you repeat it?",
                full_markdown="Empty prompt received.",
            )

        self.chat_history.append(
            types.Content(role="user", parts=[types.Part.from_text(text=safe_prompt)])
        )
        if len(self.chat_history) > 16:
            self.chat_history = self.chat_history[-16:]

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model,
                contents=self.chat_history,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    tools=[{"google_search": {}}],
                    temperature=0.6,
                ),
            )
            full_text = response.text or "Sorry, I could not generate a response."
            self.chat_history.append(
                types.Content(role="model", parts=[types.Part.from_text(text=full_text)])
            )

            code, filename = self._extract_code_block(full_text)
            spoken = self._strip_code_for_speech(full_text)
            return SuhaResponse(
                spoken_text=spoken,
                full_markdown=full_text,
                extracted_code=code,
                code_filename=filename,
            )
        except Exception as exc:
            logger.exception("Gemini generation error: %s", exc)
            return SuhaResponse(
                spoken_text="I ran into a network issue reaching my AI brain. Please try again.",
                full_markdown=f"AI Error: {type(exc).__name__}",
            )
