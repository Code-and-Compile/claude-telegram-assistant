# Inbox format

One UTF-8 JSON file per post in `<user folder>/<BOT_FOLDER>/inbox/`, named `<id>.json`. The bot deletes a file once it has read it, normally within a minute. An unreadable file is renamed to `.bad` and the owner is told.

Post written elsewhere, which the bot adapts for Telegram:

```json
{"id": "linkedin-123", "due": "2026-12-18T09:00:00+01:00", "text": "Full text\n\nFirst comment: https://..."}
```

Finished Telegram post, sent as written after approval:

```json
{"id": "tg-watering-tip", "ready": true, "topic": "Plant care", "due": "2026-12-18T18:00:00+01:00", "text": "Final text", "media": "C:\\path\\to\\clip.mp4"}
```

Cancel: `{"id": "tg-watering-tip", "cancel": true}`

- `id`: short and unique. The same `id` replaces the earlier draft, unless it has already been sent.
- `due`: optional, with UTC offset. Without it, the post goes out on approval.
- `topic`: exact topic name, optional. The owner can change it on the card.
- `text`: plain text, because Markdown symbols would be shown as they are. At most 3300 characters, or 1024 with media, where most emoji count as two.
- `media`: optional full path or https link. One file: MP4 or GIF up to 50 MB; JPG, PNG or WebP up to 10 MB.
- Keep advert labels such as "Anzeige" or "Paid partnership". Never invent prices, dates or links.
- Write one Telegram post per piece of content, even if it also runs on other platforms, and at most about one a day.
