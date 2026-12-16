@echo off
title Telegram assistant
cd /d "%~dp0"
uv run python bot.py
pause
