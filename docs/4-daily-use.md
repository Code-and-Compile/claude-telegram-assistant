# 4. Use it every day

You control the bot in your **private chat** with it. It understands commands and buttons, not normal conversation.

## Answer members

You don't have to do anything. When someone asks an important question, you get a card like this:

```text
💰 Possible sale from Anna

“How much is the starter box?”

Draft:
The starter plant box is €29. You can order it here: https://example.com/starter-box

[✅ Approve]  [✏️ Edit]  [⏭ Skip]
```

The heading shows the type of question.

## Create posts

| You want | Send this to your bot |
|---|---|
| A post about a subject | `/post 3 tips for watering in winter` |
| A post about a page on your site | `/post https://example.com/winter-care` |
| A special offer | `/offer Starter box, €19 until Sunday, https://example.com/starter-box` |
| A LinkedIn post for Telegram | `/linkedin` and the text of the post |
| The same at a set time | `/linkedin 2026-12-18 09:00` and the text of the post |

For pages on your site, add its address to `ALLOWED_HOSTS` in `.env` first, for example `ALLOWED_HOSTS=example.com`.

You can also enter your site as `ARTICLE_SITE`. The bot then drafts a post for each new page. Your site needs a `sitemap.xml`.

## Send videos, GIFs and pictures

Claude Code can prepare these for you if you installed the skill. Say, for example: *"Give my Telegram bot this video for Friday at 9, in the topic Plant care."* You get a card with the video and approve it as usual. The computer has to be on at that time.

## See what is going on

| Command | What you get |
|---|---|
| `/status` | Waiting drafts, planned posts and today's Claude calls |
| `/leads` | Possible sales from the last 7 days |
| `/summary` | What members asked in the last 7 days. It also comes every Monday. |
| `/topics` | The topics where the bot can post |
| `/check` | Looks for new pages on your site now |
| `/pause` and `/resume` | Stops or restarts reading the group |
| `/help` | All commands |

## Start it with Windows

Open the bot's folder, right-click an empty area, choose **Open in Terminal** and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\autostart.ps1
```

The bot then starts in a minimised window whenever you sign in. To turn this off, run the same line with ` -Off` at the end.

**Next:** [5. Fix problems](5-fix-problems.md)
