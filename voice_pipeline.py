import asyncio
import io
import logging
import os
import tempfile
import wave
from typing import Any, Callable, Coroutine

import discord
from discord.ext import voice_recv
import edge_tts
import speech_recognition as sr

logger = logging.getLogger("SUHA.VoicePipeline")


async def synthesize_tts_mp3(text: str, voice: str) -> str:
    fd, temp_path = tempfile.mkstemp(prefix="suha_tts_", suffix=".mp3")
    os.close(fd)
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(temp_path)
    return temp_path


def pcm_to_wav_bytes(pcm_data: bytes, sample_rate: int = 48000, channels: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_data)
    return buf.getvalue()


def transcribe_wav_bytes(wav_bytes: bytes) -> str:
    recognizer = sr.Recognizer()
    with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
        audio = recognizer.record(source)
    try:
        return recognizer.recognize_google(audio, language="en-US")
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as exc:
        logger.warning("STT service error: %s", exc)
        return ""


class OwnerSpeechSink(voice_recv.AudioSink):
    def __init__(
        self,
        owner_id: int,
        loop: asyncio.AbstractEventLoop,
        on_utterance: Callable[[str], Coroutine[Any, Any, None]],
        silence_timeout: float = 1.4,
    ):
        super().__init__()
        self.owner_id = owner_id
        self.loop = loop
        self.on_utterance = on_utterance
        self.silence_timeout = silence_timeout
        self._buffer = bytearray()
        self._flush_task: asyncio.TimerHandle | None = None
        self._processing = False

    def wants_opus(self) -> bool:
        return False

    def write(self, user: discord.User | discord.Member | None, data: voice_recv.VoiceData) -> None:
        if user is None or user.id != self.owner_id or self._processing:
            return
        if not data.pcm:
            return

        self._buffer.extend(data.pcm)

        if len(self._buffer) > 2_880_000:
            self._schedule_flush(delay=0.05)
        else:
            self._schedule_flush(delay=self.silence_timeout)

    def _schedule_flush(self, delay: float) -> None:
        if self._flush_task:
            self._flush_task.cancel()
        self._flush_task = self.loop.call_later(
            delay, lambda: asyncio.run_coroutine_threadsafe(self._flush_audio(), self.loop)
        )

    async def _flush_audio(self) -> None:
        if self._processing or len(self._buffer) < 32_000:
            self._buffer.clear()
            return

        self._processing = True
        raw_pcm = bytes(self._buffer)
        self._buffer.clear()

        try:
            wav_bytes = pcm_to_wav_bytes(raw_pcm)
            transcript = await asyncio.to_thread(transcribe_wav_bytes, wav_bytes)
            if transcript.strip():
                await self.on_utterance(transcript.strip())
        finally:
            self._processing = False

    def cleanup(self) -> None:
        if self._flush_task:
            self._flush_task.cancel()
        self._buffer.clear()
