# Running the bot

## Owner commands (private chat with the bot)

| Command | What it does |
|---|---|
| `/post <link or subject>` | Drafts a post |
| `/offer <notes>` | Drafts an offer from the owner's notes (price, dates, link) |
| `/linkedin [YYYY-MM-DD HH:MM] <text>` | Adapts a LinkedIn post, optionally for a set time |
| `/linkedin` | Checks Metricool now, if connected |
| `/check` | Looks for new pages on `ARTICLE_SITE` (also every 6 hours) |
| `/summary` | Questions of the last 7 days (also Mondays at 09:00) |
| `/leads` | Possible sales of the last 7 days |
| `/topics` | Topics the bot can post in |
| `/pause`, `/resume` | Stops or restarts reading the group |
| `/status` | Waiting drafts, Claude calls today, planned posts |
| `/id` | Shows the chat's ID |

In a group topic, the owner sends `/topic@BotUsername` to add it and `/topic@BotUsername off` to remove it.

## Cost (Claude API, first real calls in December 2026)

- Sorting a message: far less than a cent with Haiku.
- A short draft: about 2 to 5 cents. A draft that includes the list of site pages: about 10 cents with a large site.
- `MAX_CLAUDE_CALLS_PER_DAY` stops a busy or spammed group from running up a bill. The Console's spend limit is the second safety net; check there whether it is monthly.

## Common problems

| What happens | Likely cause |
|---|---|
| The bot answers nothing | It isn't running, or the command is misspelled |
| It sees commands but not questions | It isn't an admin in the group |
| Questions from the owner get no card | Intended: it skips the owner, bots and anonymous admins |
| No card for a member's message | Sorted as chatter, under 6 letters, paused, or the daily limit is reached. Check `/status` |
| It still uses the old group or old facts | `.env` and the knowledge files are read only at start: save, then restart |
| "Conflict" errors | Two copies run with the same token |
| "Already running in another window" | Intended: close the second window |
| Posts go to General | Topics aren't registered with `/topic`, or the name in the inbox file doesn't match |
| Video shown square or with no length | Its size must be sent along; `media.video_info` does this for MP4 |
| Links or prices flagged with a warning | They aren't in the knowledge files. Check them, and add them if they are right |

If a token leaks, the owner sends `/revoke` to @BotFather and puts the new token in `.env`.

## Limits to explain honestly

- A bot can't read messages from before it joined. For older ones, the owner can export the chat from Telegram Desktop as JSON.
- Messages are stored locally for 2 days, drafts for 30. Member names are not sent to Claude, but message text is.
- It answers only from its knowledge files and general subject knowledge, so someone must keep prices and offers current.
- The Metricool API needs a paid Metricool plan. The inbox does the same job without it.

## Lessons from the first bot

- Give setup steps one at a time and say exactly where to click. Explain "token" and "API key" separately, because they are easily mixed up.
- Change the display name later with `/setname` in @BotFather; the username can't be changed there.
- Put the long page list only into requests that need it. It was most of the cost of a draft.
- Show the file to the owner first and reuse Telegram's `file_id` for the group, so the group gets exactly what was approved.
- Keep advert labels when adapting sponsored posts, and remind the owner to check that the agreement covers Telegram.
