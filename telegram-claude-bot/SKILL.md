---
name: telegram-claude-bot
description: Build, set up, change or repair a Telegram group bot that uses Claude to read the group, draft replies and posts, and ask the owner to approve everything first. Use whenever the user wants a new or second Telegram bot, an assistant for a group, brand or client, wants to connect a Telegram group or community with Claude, or asks how such a bot is set up, moved to another group, started with Windows, limited in cost or fixed.
---

# Telegram group bot with Claude

`assets/bot/` holds a complete, tested bot (Python, run with `uv`). It long-polls Telegram, so it needs no server or public address. Copy it and fill in settings; do not write a bot from scratch.

What it does: sorts group messages (Claude Haiku), drafts replies to the important ones and drafts posts (Claude Opus), and sends each draft to the owner's private chat as a card with Approve, Edit, Skip and Change topic. Nothing reaches the group without the owner's tap. Keep that rule in every change, because the bot speaks publicly in the owner's name.

## Before you start

Find out, from the conversation or with one short round of questions:

1. Which group, and who is it for? (becomes `ORG_DESCRIPTION` and `GROUP_SUBJECT`)
2. Bot name and tone of voice.
3. Products, prices, payment methods, offers and policies, or a website to read them from.
4. Is there a blog or wiki whose new pages should become posts? It needs a `/sitemap.xml`.
5. Where should the bot live? Choose a permanent folder, not a session or temp folder, because the bot runs from there every day.

Adapt the categories in `TRIAGE_SYSTEM` (and the matching `LABELS` in `bot.py` and `Literal` in `brain.py`) only if the group really needs different ones.

## Build it

1. Copy `assets/bot/` to the chosen folder, including the dotfiles.
2. Fill in `knowledge/courses.md`, `knowledge/downloads.md` and `knowledge/style.md`. Use only facts from the user or their website. Remove the placeholder lines in brackets. Leave unknown facts out and tell the user what is missing: the bot says it doesn't know rather than inventing.
3. Copy `.env.example` to `.env`. Fill in `ORG_DESCRIPTION`, `GROUP_SUBJECT`, `BOT_FOLDER`, `ARTICLE_SITE` and `ALLOWED_HOSTS`. Give every bot its own `BOT_FOLDER`, or two bots will read each other's posts.
4. Check that `uv` is installed (`winget install astral-sh.uv` on Windows), then run `uv sync` and `uv run python -m unittest`. All tests use local stand-ins and cost nothing.
5. Guide the user through the setup below, one step at a time.

## Set it up with the user

The user does the steps that involve secrets. Never ask them to paste the bot token or an API key into the chat, and never print `.env`; check only whether a line is filled.

1. **Bot:** in Telegram, message @BotFather, send `/newbot`, choose a display name and a username ending in `bot`. Copy the token into `TELEGRAM_BOT_TOKEN`.
2. **Claude key:** https://platform.claude.com/keys/api-keys, into `ANTHROPIC_API_KEY`. API use is paid separately from a claude.ai plan. Suggest a monthly spend limit in the Console.
3. **Start it:** double-click `start-bot.bat`, or `uv run python bot.py`. Without IDs it runs in setup mode.
4. **Owner ID:** the user sends `/id` to the bot in a private chat and puts the number in `OWNER_ID`.
5. **Test group first:** add the bot to a private test group and make it an admin. Without admin it only sees commands and replies to itself. It needs no extra rights: advise turning off ban, delete and change info, and leaving "Remain anonymous" off.
6. **Group ID:** send `/id@BotUsername` in the group and put the answer, including the minus sign, in `GROUP_ID`.
7. **Restart**, then test with a question from a second account, because the bot ignores the owner's own messages in the group.
8. **Real group:** add the bot, make it an admin, change `GROUP_ID`, restart.
9. **Topics:** if the group has topics, the owner sends `/topic@BotUsername` in each one the bot may post in.
10. **Tell the members.** Suggest a pinned note saying that an AI assistant reads messages and that a person checks every answer. Mention the privacy policy.

## Start with Windows

Run `autostart.ps1`. It adds a shortcut to the user's Startup folder, so the bot starts minimised when they sign in. `-Off` removes it. Give each bot its own `-Name`.

Claude's desktop app can have a private copy of AppData, so run the script in the user's own terminal (`run_in_terminal`, or give them the command) and check the result there:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\autostart.ps1 -Name "Plant bot"
```

The PC must be on and awake. Telegram keeps missed messages for up to 24 hours. For all-day use, suggest a small server.

## Let Claude hand over posts

The bot reads `<user folder>/<BOT_FOLDER>/inbox/*.json`, so Claude can plan a post in chat and leave it for approval. Offer the user a small skill for this. Read `references/inbox.md` for the file format and rules.

## When something is wrong, or the user wants a change

Read `references/operations.md`: commands, costs, limits, common problems and lessons from the first bot.

After any code change, run the tests and tell the user to restart the bot. Do not start a second copy with the same token while theirs is running: Telegram allows only one. Do not stop the user's own window; ask them to press Ctrl+C there, which can take up to a minute.
