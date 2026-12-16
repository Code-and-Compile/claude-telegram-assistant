# Claude Telegram Assistant

A Telegram bot that reads your group, finds the important questions and drafts answers with Claude. **Nothing reaches your group until you tap Approve.**

I built it for the Telegram community of [Code & Compile](https://codeandcompile.com), my online school for PLC, HMI and industrial IoT. This is a clean version that you can set up for your own group.

## Start here

| Step | Tutorial |
|---|---|
| 1 | [Get your bot token and Claude key](docs/1-get-your-keys.md) |
| 2 | [Set up the bot](docs/2-set-up-the-bot.md), with Claude Code or by hand |
| 3 | [Teach it, test it, go live](docs/3-teach-test-go-live.md) |
| 4 | [Use it every day](docs/4-daily-use.md) |
| 5 | [Fix problems](docs/5-fix-problems.md) |

You don't need to write any code. Want the overview first? Read the 📘 [illustrated guide (PDF)](docs/guide.pdf).

## How it works

```mermaid
flowchart TD
    A[A member writes in your group] --> B{A small Claude model:<br/>is this important?}
    B -- No --> C[Nothing happens]
    B -- Yes --> D[A stronger Claude model drafts an answer<br/>from your prices, links and tone of voice]
    D --> E[You get a private card:<br/>Approve, Edit or Skip]
    E -- Approve --> F[The answer appears in your group]
```

It can also draft posts and course offers, adapt LinkedIn posts, send videos, GIFs and pictures at a planned time, and give you a weekly summary of what members asked.

## What you need

- A Telegram bot token, free from [@BotFather](https://t.me/BotFather)
- A [Claude API key](https://platform.claude.com/keys/api-keys). It is paid by use, separately from a Claude plan. Set a spend limit there.
- [uv](https://docs.astral.sh/uv/), which installs Python and everything else for you. On Windows: `winget install astral-sh.uv`
- A computer that stays on while the bot works

My own bot costs about 2 to 5 cents for a simple draft and about 10 cents for a draft that uses my full article list (December 2026). Your costs depend on your group.

## Privacy and safety

- **Never share your `.env` file.** If someone gets your bot token, send `/revoke` to @BotFather.
- The text of members' messages goes to the Claude API. Their names do not.
- The bot keeps messages on your computer for 2 days and drafts for 30 days.
- Tell your members that an AI assistant reads the group, and check the privacy rules that apply to you.
- Claude can make mistakes. Read every draft before you approve it.

## Good to know

I use this on Windows. It should also run on macOS and Linux, but I haven't tested that.

This is a free project without guaranteed support. If you find a problem, open an issue, and remove tokens and private messages from it first.

It isn't made or endorsed by Anthropic or Telegram.

## What's in this repo

| Folder | What it is |
|---|---|
| `docs` | The tutorials and the guide |
| `telegram-claude-bot` | The skill for Claude Code |
| `telegram-claude-bot/assets/bot` | The bot itself |
| `telegram-claude-bot/references` | Details on commands, costs and the [format for planned posts](telegram-claude-bot/references/inbox.md) |

## Learn more

[Courses](https://codeandcompile.com) · [Free wiki](https://wiki.codeandcompile.com) · [Flashcards](https://cards.codeandcompile.com) · [LinkedIn](https://www.linkedin.com/in/singhrajvir/) · [Instagram](https://www.instagram.com/rajvir.codeandcompile/) · [YouTube](https://www.youtube.com/thegeterrdone)

## Licence

[MIT](LICENSE): you may use, change and share it, also commercially. Keep the licence text.
