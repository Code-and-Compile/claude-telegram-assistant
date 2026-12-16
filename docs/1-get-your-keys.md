# 1. Get your bot token and Claude key

Your bot needs two keys. Both work like passwords, so **never post them in a chat, a screenshot or a video**.

| Key | What it's for | Where it comes from |
|---|---|---|
| Bot token | Lets the program use your Telegram bot | @BotFather in Telegram |
| Claude API key | Lets the program use Claude | Claude Console |

## Create your Telegram bot

1. In Telegram, open [@BotFather](https://t.me/BotFather). Check the blue tick, because there are fake copies.
2. Send `/newbot`.
3. Send a **display name**, for example `Plant Helper`. Members see this name. You can change it later with `/setname`.
4. Send a **username** that ends in `bot`, for example `my_plant_helper_bot`.
5. BotFather replies with your **token**, a long text with a colon in the middle. Keep it private.

## Get your Claude API key

1. Sign in to the [Claude Console](https://platform.claude.com/keys/api-keys).
2. Create a key and copy it. You can see the full key only once.
3. Check that your account has credit for the API. It is paid separately from a Claude plan.
4. Set a monthly **spend limit** in the Console, so the bot can't cost more than you want.

## Check

- [ ] I have a bot token
- [ ] I have a Claude API key
- [ ] I have set a spend limit

**Next:** [2. Set up the bot](2-set-up-the-bot.md)
