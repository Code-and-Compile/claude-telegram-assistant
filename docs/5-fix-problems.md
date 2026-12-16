# 5. Fix problems

Start with two checks: is the bot's window open, and what does `/status` say?

| What you see | What to do |
|---|---|
| `uv` is not recognized | Close the window and open a new one. If that doesn't help, sign out of Windows and in again. |
| `TELEGRAM_BOT_TOKEN is missing` | The settings file must be called exactly `.env`, not `.env.txt`, and be in the bot's folder. |
| `Telegram refused the bot token` | Copy the token from @BotFather again, without spaces. |
| `Claude rejected the API key` | Copy the key again, or create a new one in the Claude Console. |
| The bot doesn't answer `/status` or `/help` | Check that `OWNER_ID` and `GROUP_ID` are both filled in, then restart the bot. |
| It answers commands but misses questions in the group | Make it an admin in the group. |
| Your own question gets no card | That's normal. Test from a second account. |
| A member's question gets no card | The bot may be paused or at its daily limit. Check `/status`. It may also have taken the message for small talk. |
| It still uses the old group or price | Save the file and restart the bot. |
| `The bot is already running in another window` | Close the second window. Only one copy can run. |
| Posts land in General | Send `/topic@YourBotUsername` in the right topic, then use **📍 Change topic** on the card. |
| `Daily limit ... reached` | Wait until midnight UTC, or raise `MAX_CLAUDE_CALLS_PER_DAY` in `.env`. |

## Someone else has your token or key

1. **Bot token:** send `/revoke` to @BotFather and put the new token in `.env`.
2. **Claude key:** delete it in the Claude Console and create a new one.
3. Restart the bot.

## Still stuck?

[Open an issue](https://github.com/Code-and-Compile/claude-telegram-assistant/issues) and describe what you did and what you saw. **Remove tokens, keys and private messages first.** Everyone can read issues.
