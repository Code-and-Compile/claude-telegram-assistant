# 3. Teach it, test it, go live

## Teach your bot

The bot takes your prices, links and policies from three text files in its `knowledge` folder. Open them with Notepad and replace the examples in brackets.

| File | What goes in |
|---|---|
| `courses.md` | Products or courses, prices, payment, offers and common questions |
| `downloads.md` | Official download pages. Leave it empty if you don't need it. |
| `style.md` | Your bot's name and tone of voice |

A good entry is short and exact:

```text
## Products or courses
- Starter plant box, for beginners, €29, https://example.com/starter-box

## Payment
- We accept card and PayPal. If a payment fails, write to help@example.com.

## Current offers
- No offer at the moment.
```

**Leave out what you don't know.** The bot is told to say so instead of inventing an answer, and it warns you about any price or link that isn't in your files.

Restart the bot after every change to these files or to `.env`.

## Test it

Ask your questions **from a second account** or ask a friend. The bot ignores your own messages in the group.

| Send this in the test group | What should happen |
|---|---|
| A question about a price | You get a card with the right price |
| A question you haven't covered | The draft says it doesn't know, or the card says the bot isn't sure |
| "Thanks, have a nice day!" | Nothing |

Then try the buttons:

1. Tap **✏️ Edit** and reply with your own text. You get a new card.
2. Tap **✅ Approve** on it. The answer appears in the group.
3. Tap **⏭ Skip** on another card. Nothing is sent.

Wrong answer? Correct the text files, restart the bot and ask again.

## Go live

1. Add the bot to your real group and make it an admin.
2. Send `/id@YourBotUsername` there.
3. Put the new number in `GROUP_ID` and restart the bot.
4. If your group has topics, open each topic where the bot may post and send `/topic@YourBotUsername`.
5. Pin a short note, so members know. For example:

   > An AI assistant reads this group and helps us answer questions. A person checks every answer before it is sent.

Check your privacy policy too, because the text of the messages goes to the Claude API.

**Next:** [4. Use it every day](4-daily-use.md)
