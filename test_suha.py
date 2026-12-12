import pytest
from ai_engine import SuhaAIEngine
from config import load_config
from voice_pipeline import pcm_to_wav_bytes


def test_config_validation(monkeypatch):
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "test_token")
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    monkeypatch.setenv("OWNER_DISCORD_ID", "987654321012345678")
    cfg = load_config()
    assert cfg.owner_id == 987654321012345678


def test_config_rejects_non_numeric_owner(monkeypatch):
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "test_token")
    monkeypatch.setenv("GEMINI_API_KEY", "test_key")
    monkeypatch.setenv("OWNER_DISCORD_ID", "not_an_id")
    with pytest.raises(ValueError, match="OWNER_DISCORD_ID"):
        load_config()


def test_code_block_extraction_and_speech_sanitization():
    engine = SuhaAIEngine(api_key="dummy_key")
    sample_md = (
        "Here is your Python script:\n"
        "```python\n"
        "print('Hello from SUHA')\n"
        "```\n"
        "Run it with python."
    )
    code, filename = engine._extract_code_block(sample_md)
    spoken = engine._strip_code_for_speech(sample_md)

    assert filename == "suha_generated.py"
    assert code == "print('Hello from SUHA')"
    assert "```" not in spoken
    assert "text channel" in spoken


def test_pcm_to_wav_header():
    dummy_pcm = b"\x00\x00" * 4800
    wav_data = pcm_to_wav_bytes(dummy_pcm)
    assert wav_data[:4] == b"RIFF"
    assert wav_data == b"WAVE"
