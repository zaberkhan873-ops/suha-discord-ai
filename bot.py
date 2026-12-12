import asyncio
import io
import logging
import os

import discord
from discord.ext import commands, voice_recv

from ai_engine import SuhaAIEngine
from config import load_config
from voice_pipeline import OwnerSpeechSink, synthesize_tts_mp3

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("SUHA.Bot")


class SuhaBot(commands.Bot):
    def __init__(self, config):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.voice_states = True
        super().__init__(command_prefix="!", intents=intents)
        self.cfg = config
        self.ai = SuhaAIEngine(api_key=config.gemini_api_key)
        self.active_log_channel: discord.TextChannel | None = None
        self.speech_lock = asyncio.Lock()

    def is_owner_user(self, user_id: int) -> bool:
        return user_id == self.cfg.owner_id

    async def speak_in_vc(self, vc: voice_recv.VoiceRecvClient, text: str) -> None:
        if not vc or not vc.is_connected():
            return

        mp3_path = await synthesize_tts_mp3(text, self.cfg.tts_voice)
        done_event = asyncio.Event()

        def _after_play(error: Exception | None) -> None:
            if error:
                logger.error("Playback error: %s", error)
            if os.path.exists(mp3_path):
                try:
                    os.remove(mp3_path)
                except OSError:
                    pass
            self.loop.call_soon_threadsafe(done_event.set)

        while vc.is_playing():
            await asyncio.sleep(0.2)

        source = discord.FFmpegPCMAudio(mp3_path)
        vc.play(source, after=_after_play)
        await done_event.wait()

    async def handle_voice_utterance(self, transcript: str) -> None:
        async with self.speech_lock:
            logger.info("Owner said: %s", transcript)
            if self.active_log_channel:
                await self.active_log_channel.send(f"**You (VC):** {transcript}")

            reply = await self.ai.ask(transcript)

            if self.active_log_channel:
                await self._send_rich_reply(self.active_log_channel, reply)

            for vc in self.voice_clients:
                if isinstance(vc, voice_recv.VoiceRecvClient) and vc.is_connected():
                    await self.speak_in_vc(vc, reply.spoken_text)

    async def _send_rich_reply(self, channel: discord.abc.Messageable, reply) -> None:
        if reply.extracted_code:
            file_bytes = io.BytesIO(reply.extracted_code.encode("utf-8"))
            discord_file = discord.File(fp=file_bytes, filename=reply.code_filename)
            summary = reply.full_markdown[:1800]
            await channel.send(content=f"**SUHA:**\n{summary}", file=discord_file)
        else:
            for i in range(0, len(reply.full_markdown), 1900):
                chunk = reply.full_markdown[i : i + 1900]
                prefix = "**SUHA:** " if i == 0 else ""
                await channel.send(f"{prefix}{chunk}")


def main() -> None:
    cfg = load_config()
    bot = SuhaBot(cfg)

    @bot.event
    async def on_ready():
        logger.info("SUHA is online as %s (ID: %s)", bot.user, bot.user.id)

    @bot.command(name="join")
    async def join_vc(ctx: commands.Context):
        if not bot.is_owner_user(ctx.author.id):
            await ctx.reply("Access denied. Only my owner can command SUHA.")
            return

        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.reply("Join a Voice Channel first, then type `!join`.")
            return

        bot.active_log_channel = ctx.channel
        target_channel = ctx.author.voice.channel

        if ctx.voice_client:
            await ctx.voice_client.move_to(target_channel)
            vc = ctx.voice_client
        else:
            vc = await target_channel.connect(cls=voice_recv.VoiceRecvClient)

        sink = OwnerSpeechSink(
            owner_id=cfg.owner_id,
            loop=bot.loop,
            on_utterance=bot.handle_voice_utterance,
        )
        vc.listen(sink)
        await ctx.send(f"SUHA joined **{target_channel.name}** and is listening to you!")
        await bot.speak_in_vc(vc, "Assalamu alaikum! SUHA is online and listening. Tell me what you need.")

    @bot.command(name="leave")
    async def leave_vc(ctx: commands.Context):
        if not bot.is_owner_user(ctx.author.id):
            return
        if ctx.voice_client:
            await ctx.voice_client.disconnect(force=True)
            await ctx.send("SUHA disconnected from voice.")

    @bot.command(name="suha")
    async def ask_text(ctx: commands.Context, *, prompt: str):
        if not bot.is_owner_user(ctx.author.id):
            await ctx.reply("Access denied. Only my owner can command SUHA.")
            return

        async with ctx.typing():
            reply = await bot.ai.ask(prompt)
            await bot._send_rich_reply(ctx.channel, reply)
            if ctx.voice_client and isinstance(ctx.voice_client, voice_recv.VoiceRecvClient):
                await bot.speak_in_vc(ctx.voice_client, reply.spoken_text)

    bot.run(cfg.discord_token)


if __name__ == "__main__":
    main()
