# Telegram group assistant

Reads a Telegram group, drafts replies and posts with Claude, and asks the owner to approve each one. Nothing is sent to the group without that approval.

- Settings: `.env` (copy `.env.example`). Never share this file.
- What the bot knows: the files in `knowledge/`. Restart the bot after changing them.
- Start: double-click `start-bot.bat`. Stop: press Ctrl+C in its window.
- Start with Windows: run `autostart.ps1` in PowerShell. Switch it off with `-Off`.
- Tests: `uv run python -m unittest`
- Commands: send `/help` to the bot in a private chat.
