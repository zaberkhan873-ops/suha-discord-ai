# SUHA Voice AI

Personal Discord voice and text AI assistant built with Python, `discord.py`, `discord-ext-voice-recv`, Google Gemini, and `edge-tts`.

## Features
- Joins Discord Voice Channels (`!join`) and leaves (`!leave`)
- Listens to the authorized owner's voice and replies with speech + text
- Generates code and attaches files in Discord (`!suha` or voice request)

## Note on Hosting
- GitHub stores the repository and runs CI checks via GitHub Actions.
- Running a live Discord Voice Channel bot requires a persistent runtime host with `FFmpeg` installed and environment variables configured.
