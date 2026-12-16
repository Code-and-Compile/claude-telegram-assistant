# 2. Set up the bot

Choose one way:

- **[A. Claude Code guides you](#a-claude-code-guides-you):** easiest if you already use Claude Code
- **[B. Do it by hand](#b-do-it-by-hand):** no Claude Code needed

For both, first click **Code → Download ZIP** on the [main page](https://github.com/Code-and-Compile/claude-telegram-assistant) and unpack the file.

## A. Claude Code guides you

1. Copy the folder `telegram-claude-bot` into the skills folder in your user folder. Create the folder if it doesn't exist.
   - Windows: `C:\Users\YourName\.claude\skills`
   - macOS and Linux: `~/.claude/skills`
2. Start a new Claude Code session and say:

   > Build a Telegram bot for my group.

3. Answer its questions about your group, prices and tone of voice.
4. When it asks for the token and the key, put them in the `.env` file **yourself**. Don't paste them into the chat.

Claude guides you through the rest, including the test group. After that, continue with [4. Use it every day](4-daily-use.md).

## B. Do it by hand

These steps are for Windows. On macOS or Linux, use your terminal and `cp .env.example .env`.

### Install uv

`uv` installs Python and everything else the bot needs. Open PowerShell and run:

```powershell
winget install astral-sh.uv
```

On other systems, follow the [uv instructions](https://docs.astral.sh/uv/getting-started/installation/).

### Copy the bot to its own folder

1. In the unpacked ZIP, open `telegram-claude-bot`, then `assets`.
2. Copy the folder `bot` to a place where it can stay, for example `Documents\telegram-bot`.

### Fill in the settings

1. Open the new folder. Right-click an empty area and choose **Open in Terminal**.
2. Create your settings file and open it:

   ```powershell
   copy .env.example .env
   notepad .env
   ```

3. Fill in these four lines, without spaces around `=`:

   ```ini
   TELEGRAM_BOT_TOKEN=your token from BotFather
   ANTHROPIC_API_KEY=your key from the Claude Console
   ORG_DESCRIPTION=Green Thumb, an online shop and community for indoor plants
   GROUP_SUBJECT=plant care, pests, pots and soil
   ```

4. Leave `OWNER_ID` and `GROUP_ID` empty for now. Save the file.

### Tell the bot who you are

1. Double-click `start-bot.bat`. The window should show `SETUP MODE`.
2. In Telegram, open your bot, tap **Start** and send `/id`. It replies with `OWNER_ID=` and a number.
3. Create a new **private group** for testing. Add your bot and make it an **admin**. Without that, it can't read normal messages. It doesn't need the rights to ban people, delete messages or change the group. Leave "Remain anonymous" off.
4. In that group, send `/id@YourBotUsername`. It replies with `GROUP_ID=` and a number.
5. Put both numbers in `.env` and save it. The group number starts with a minus sign, and you need that too.
6. In the bot's window, press **Ctrl+C** to stop it. This can take up to a minute. If Windows asks whether to end the batch job, type `Y`. Then start the bot again.

The bot now works. Before you test it, teach it about your business.

**Next:** [3. Teach it, test it, go live](3-teach-test-go-live.md)
