import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class BotConfig:
    discord_token: str
    gemini_api_key: str
    owner_id: int
    tts_voice: str = "en-US-AvaNeural"
    max_prompt_chars: int = 2000


def load_config() -> BotConfig:
    token = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    owner_raw = os.getenv("OWNER_DISCORD_ID", "").strip()
    voice = os.getenv("SUHA_VOICE_NAME", "en-US-AvaNeural").strip()

    if not token:
        raise ValueError("Missing required environment variable: DISCORD_BOT_TOKEN")
    if not gemini_key:
        raise ValueError("Missing required environment variable: GEMINI_API_KEY")
    if not owner_raw.isdigit():
        raise ValueError("OWNER_DISCORD_ID must be a valid numeric Discord User ID")

    return BotConfig(
        discord_token=token,
        gemini_api_key=gemini_key,
        owner_id=int(owner_raw),
        tts_voice=voice or "en-US-AvaNeural",
    )
