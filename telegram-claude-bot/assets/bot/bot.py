"""Telegram group assistant. Nothing reaches the group until the owner taps Approve."""
import datetime as dt
import json
import logging
import os
import pathlib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic

import media
import wiki
from brain import Brain, make_client
from metricool import MENTION, Metricool, MetricoolError
from store import Store
from telegram import Telegram, TelegramError, TelegramUnclear

log = logging.getLogger("bot")
HERE = pathlib.Path(__file__).parent
LABELS = {"buying_interest": "💰 Possible sale", "course_question": "🎓 Course question",
          "technical_question": "🔧 Technical question", "download_request": "📥 Download request", "complaint": "⚠️ Complaint"}
AD = re.compile(r"\b(anzeige|werbung|paid partnership|sponsored|advert)", re.I)
LATE = 6 * 3600  # a scheduled post missed by more than this needs your approval again
HELP = """Commands (only you can use them):
/post <wiki link or topic> - draft a post
/offer <your notes> - draft a course offer
/linkedin <pasted post> - adapt a LinkedIn post. Start with a time such as 2026-12-18 09:00 to schedule it
/linkedin - check your Metricool schedule now
/check - look for new wiki articles now
/summary - what members asked in the last 7 days
/leads - possible sales from the last 7 days
/topics - the group topics I can post in
/pause and /resume - stop or restart reading the group
/status - what the bot is doing

Nothing is sent to the group until you tap Approve."""


def load_env(path):
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def only_copy(path):
    """Hold a lock file while running. Returns None if another copy of the bot already holds it."""
    f = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


class Bot:
    def __init__(self, tg, brain, store, owner_id=None, group_id=None, topic_id=None,
                 call_limit=300, check_hours=6, workers=2, metricool=None, inbox=None):
        self.tg, self.brain, self.store = tg, brain, store
        self.owner, self.topic = owner_id, topic_id
        # Telegram gives a group a new ID when it becomes a supergroup.
        self.moved_key = f"moved:{group_id}"
        moved = store.get(self.moved_key)
        self.group = int(moved) if moved else group_id
        self.ready = bool(self.owner and self.group and brain)
        self.call_limit, self.check_every = call_limit, check_hours * 3600
        self.next_check = 0
        self.username = "YourBotName"  # filled in by run()
        self.check_lock = threading.Lock()
        self.metricool, self.next_sync, self.sync_lock = metricool, 0, threading.Lock()
        self.inbox, self.inbox_lock = inbox, threading.Lock()
        self.pool = ThreadPoolExecutor(workers)

    # ---------- helpers ----------
    def tell_owner(self, text, **kw):
        return self.tg.call("sendMessage", chat_id=self.owner, text=text[:4096],
                            link_preview_options={"is_disabled": True}, **kw)

    def budget(self):
        if self.store.take_call(self.call_limit):
            return True
        day = time.strftime("%Y-%m-%d", time.gmtime())
        if self.store.get("limit_notice") != day:
            self.store.set("limit_notice", day)
            self.tell_owner(f"Daily limit of {self.call_limit} Claude calls reached. I'm not reading the group "
                            "until midnight UTC. Change MAX_CLAUDE_CALLS_PER_DAY in .env to raise it.")
        return False

    def submit(self, fn, *args):
        def job():
            try:
                fn(*args)
            except anthropic.AuthenticationError:
                self.report("Claude rejected the API key. Check ANTHROPIC_API_KEY in .env.")
            except anthropic.RateLimitError:
                self.report("Claude's rate limit was reached, so I missed a message or post.")
            except anthropic.APIStatusError as e:
                self.report(f"Claude returned an error ({e.status_code}): {e.message[:300]}")
            except anthropic.APIConnectionError:
                self.report("I couldn't reach Claude. Check the internet connection.")
            except MetricoolError as e:
                self.report(str(e))
            except Exception as e:
                log.exception("Job failed")
                self.report(f"Something failed: {type(e).__name__}. Details are in the bot's window.")
        return self.pool.submit(job)

    def report(self, text):
        """Tell the owner about a problem, but the same one at most once an hour."""
        log.error(text)
        key = "err:" + text[:80]
        if time.time() - float(self.store.get(key, 0)) > 3600:
            self.store.set(key, time.time())
            try:
                self.tell_owner("⚠️ " + text)
            except (TelegramError, TelegramUnclear) as e:
                log.error("Could not reach the owner: %s", e)

    # ---------- cards ----------
    def place(self, d):
        """The topic a post will go to. Replies always stay where the question was asked."""
        topics = self.store.topics(self.group)
        if d["kind"] != "post" or not (topics or d["thread_id"]):
            return ""
        return topics.get(d["thread_id"] or 0) or (f"topic {d['thread_id']}" if d["thread_id"] else "General")

    def card(self, d):
        place = self.place(d)
        parts = [d["title"]]
        if d["question"]:
            parts.append(f"“{d['question'][:800]}”")
        # Telegram allows 4096 characters, and the draft itself must stay readable in full.
        if place:
            parts.append(f"📍 Goes to: {place}")
        if d["due"]:
            parts.append(f"📅 Planned for: {self.when(d['due'])}")
        parts.append(("Draft:\n" + d["body"]) if d["body"] else "No draft. Tap Edit to write the answer yourself.")
        if d["media"]:
            parts.append(f"🎬 Sent together with the {d['media'].split(':')[0]} above.")
            if media.length(d["body"] or "") > media.CAPTION:
                parts.append(f"⚠️ Too long: text with media can have {media.CAPTION} characters, and this has "
                             f"{media.length(d['body'])}. Tap Edit to shorten it.")
        if d["note"]:
            parts.append(d["note"][:600])
        return "\n\n".join(parts)

    @staticmethod
    def when(ts):
        return dt.datetime.fromtimestamp(ts).strftime("%a %d %b, %H:%M")

    def buttons(self, d):
        if d["status"] == "scheduled":
            return {"inline_keyboard": [[{"text": "📤 Send now", "callback_data": f"now:{d['id']}"},
                                         {"text": "↩️ Reopen", "callback_data": f"open:{d['id']}"}]]}
        row = [{"text": "✅ Approve", "callback_data": f"ok:{d['id']}"}] if d["body"] else []
        row += [{"text": "✏️ Edit", "callback_data": f"edit:{d['id']}"},
                {"text": "⏭ Skip", "callback_data": f"skip:{d['id']}"}]
        rows = [row]
        if d["kind"] == "post" and self.store.topics(self.group):
            rows.append([{"text": "📍 Change topic", "callback_data": f"topic:{d['id']}"}])
        return {"inline_keyboard": rows}

    def topic_buttons(self, d):
        choices = [{"text": name[:40], "callback_data": f"to:{d['id']}:{thread}"}
                   for thread, name in self.store.topics(self.group).items()]
        return {"inline_keyboard": [choices[i:i + 2] for i in range(0, len(choices), 2)]}

    def redraw(self, draft_id):
        d = self.store.draft(draft_id)
        status = "⏰ Approved. I'll send it at the planned time.\n\n" if d["status"] == "scheduled" else ""
        self.tg.call("editMessageText", chat_id=self.owner, message_id=d["card_id"], text=(status + self.card(d))[:4096],
                     link_preview_options={"is_disabled": True}, reply_markup=self.buttons(d))

    def send_card(self, draft_id):
        d = self.store.draft(draft_id)
        m = self.tell_owner(self.card(d), reply_markup=self.buttons(d))
        self.store.update_draft(draft_id, card_id=m["message_id"])

    def close_card(self, d, status):
        if d["card_id"]:
            try:
                self.tg.call("editMessageText", chat_id=self.owner, message_id=d["card_id"],
                             text=f"{status}\n\n{self.card(d)}"[:4096],
                             link_preview_options={"is_disabled": True})
            except (TelegramError, TelegramUnclear) as e:
                log.warning("Card not updated: %s", e)

    def note(self, text, source="", extra=""):
        lines = ([extra] if extra else []) + self.brain.warnings(text, source)
        return "\n".join("⚠️ " + x for x in lines)

    # ---------- group messages ----------
    def on_group_message(self, m):
        if "migrate_to_chat_id" in m:
            self.group = m["migrate_to_chat_id"]
            self.store.set(self.moved_key, self.group)
            self.tell_owner(f"Telegram gave your group a new ID. Set GROUP_ID={self.group} in .env.")
            return
        text = m.get("text") or m.get("caption") or ""
        user = m.get("from", {})
        if not text or text.startswith("/") or self.store.get("paused") == "1":
            return
        thread = m.get("message_thread_id") if m.get("is_topic_message") else None
        context = self.store.context(m["message_id"], thread)
        self.store.add_message(m["message_id"], thread, user.get("id"), text)
        # Skip you, other bots, and posts made as the group or a channel.
        if user.get("id") == self.owner or user.get("is_bot") or m.get("sender_chat"):
            return
        if len(re.findall(r"\w", text)) < 6:
            return
        self.submit(self.handle_message, m, text, thread, context)

    def handle_message(self, m, text, thread, context):
        if not self.budget():
            return
        user, quoted = m["from"], m.get("reply_to_message") or {}
        replied_to = quoted.get("text") or quoted.get("caption")
        category = self.brain.triage(context, user["id"], text, replied_to)
        if category == "ignore" or not self.budget():
            return
        r = self.brain.draft_reply(category, context, user["id"], text, replied_to)
        if not r:
            extra = "Claude couldn't draft this one."
        else:
            extra = "" if r.confident else f"Not sure about this one. {r.note_to_owner}".strip()
        body = r.reply.strip()[:2500] if r else ""
        draft_id = self.store.add_draft(
            kind="reply", title=f"{LABELS[category]} from {user.get('first_name', 'a member')}", question=text,
            body=body, note=self.note(body, extra=extra), reply_to=m["message_id"], thread_id=thread,
            lead=int(category == "buying_interest"))
        self.send_card(draft_id)

    # ---------- posts ----------
    def show_media(self, place):
        """Send the file to the owner first. Telegram keeps it, so the group gets exactly what the owner saw."""
        if not place:
            return None, ""
        try:
            kind, name, data = media.load(place)
            m = self.tg.call("send" + kind.capitalize(), http_timeout=300, upload=(kind, name, data),
                             chat_id=self.owner, **({"supports_streaming": True, **media.video_info(data)} if kind == "video" else {}))
        except media.MediaError as e:
            return None, f"{e} This post has text only."
        except (TelegramError, TelegramUnclear) as e:
            return None, f"Telegram didn't take the file ({e}). This post has text only."
        for kind in ("animation", "video", "photo"):  # a silent video comes back as an animation
            if kind in m:
                found = m[kind][-1] if kind == "photo" else m[kind]
                return f"{kind}:{found['file_id']}", ""
        return None, "Telegram didn't keep the file. This post has text only."

    def topic_thread(self, name):
        """The number of a known topic (0 is General), or None if there is no such topic."""
        return next((t for t, n in self.store.topics(self.group).items()
                     if n.casefold() == name.strip().casefold()), None)

    def make_post(self, kind, title, source, due=None, key=None, place=None):
        """False only when today's limit stopped it, so an article is tried again later."""
        if not self.budget():
            return False
        topics = self.store.topics(self.group)
        r = self.brain.draft_post(kind, source, list(topics.values()), attached=bool(place))
        if not r:
            self.tell_owner(f"{title}: Claude couldn't draft it. Try /post with a description instead.")
            return True
        body = r.post.strip()[:3300]
        thread = self.topic_thread(r.topic)
        thread = self.topic if thread is None else thread or None
        extra, (shown, problem) = "", self.show_media(place)
        if AD.search(source):
            extra = ("Paid partnership: check that your agreement covers Telegram." if AD.search(body)
                     else "The advert label is missing. Add it before you approve.")
        self.send_card(self.store.add_draft(kind="post", title=title, body=body, thread_id=thread, due=due, source=key,
                                            media=shown, note=self.note(body, source, " ".join(filter(None, (problem, extra))))))
        return True

    def post_from(self, arg):
        if not re.match(r"https?://\S+$", arg):
            self.make_post("topic", "📚 Post", arg)
            return
        if not wiki.allowed(arg):
            self.tell_owner("I can only read pages on the sites listed in ALLOWED_HOSTS in .env.")
            return
        try:
            page = wiki.page_text(arg)
        except OSError as e:
            self.tell_owner(f"I couldn't open that page ({e}).")
            return
        self.make_post("article", "📰 Post", f"Link: {arg}\n\n{page}")

    def linkedin_from(self, arg):
        m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d)\s+(.+)", arg, re.S)
        due, text = None, arg
        if m:
            try:
                due, text = dt.datetime.strptime(m[1], "%Y-%m-%d %H:%M").timestamp(), m[2]
            except ValueError:
                due = 0
            if due < time.time():
                self.tell_owner("That date and time isn't valid or has already passed. Use a time such as "
                                "2026-12-18 09:00.")
                return
        self.make_post("linkedin", "💼 LinkedIn post", text, due)

    def sync_linkedin(self, asked=False):
        """Draft LinkedIn posts due in the next 48 hours, and follow later changes in Metricool."""
        with self.sync_lock:
            posts = self.metricool.linkedin_posts()
            for d in self.store.upcoming_linkedin():
                if d["source"] not in posts:
                    if self.store.move(d["id"], d["status"], "skipped"):
                        self.store.forget(d["source"])
                        self.close_card(d, "🗑 Closed, because this post was changed, moved or removed in Metricool. "
                                           "If it's still planned, I'll send a new draft.")
                elif abs(posts[d["source"]][0] - d["due"]) > 1:
                    self.store.update_draft(d["id"], due=posts[d["source"]][0])
                    self.redraw(d["id"])
            new = self.store.unseen(posts)
            for key in sorted(new, key=lambda k: posts[k][0]):
                due, text = posts[key]
                if not self.make_post("linkedin", "💼 LinkedIn post", text, due, key):
                    return
                self.store.mark_seen([key])
            if asked and not new:
                self.tell_owner("No new LinkedIn posts in the next 48 hours.")

    def read_inbox(self):
        """Draft the posts Claude left here as JSON files: {"id", "due", "text"} or {"id", "cancel": true}.

        "ready": true means the text is final for Telegram, so it is not rewritten. It may name a "topic".
        "due" is optional; without it, the post goes out on approval.
        "media" is optional: a file on this computer or an https link."""
        with self.inbox_lock:
            for f in sorted(self.inbox.glob("*.json")):
                if time.time() - f.stat().st_mtime < 1:
                    continue  # may still be being written
                try:
                    p = json.loads(f.read_text(encoding="utf-8-sig"))
                    key, cancel = f"in:{p['id']}", p.get("cancel") is True
                    text = "" if cancel else MENTION.sub(r"\1", p["text"]).strip()
                    due = dt.datetime.fromisoformat(p["due"]).timestamp() if p.get("due") and not cancel else None
                    place = str(p.get("media") or "")
                    ready, topic = p.get("ready") is True, str(p.get("topic") or "")
                    if not cancel and (not text or ready and len(text) > 3300):
                        raise ValueError("empty or too long")
                except (ValueError, KeyError, TypeError, AttributeError) as e:
                    log.warning("Unreadable inbox file %s: %s", f.name, e)
                    f.replace(f.with_suffix(".bad"))
                    self.tell_owner(f"⚠️ I couldn't read a planned post ({f.name}). Ask Claude to send it again.")
                    continue
                old = self.store.open_from(key)
                if ready and not cancel:
                    thread, (shown, problem) = self.topic_thread(topic), self.show_media(place)
                    missing = f"I don't know the topic “{topic}”. Check where this goes." if topic and thread is None else ""
                    self.send_card(self.store.add_draft(
                        kind="post", title="📝 Post planned with Claude", body=text, due=due, source=key, media=shown,
                        thread_id=self.topic if thread is None else thread or None, note=self.note(text, extra=" ".join(filter(None, (problem, missing))))))
                elif not cancel and not self.make_post("linkedin", "💼 LinkedIn post", text, due, key, place):
                    return  # today's limit: the file stays for later
                for d in old:
                    if self.store.move(d["id"], d["status"], "skipped"):
                        self.close_card(d, "🗑 Cancelled" if cancel else "🗑 Replaced by a newer version below")
                f.unlink()

    def send_due(self):
        for d in self.store.scheduled():
            if d["due"] > time.time():
                return
            if time.time() - d["due"] > LATE:
                if self.store.move(d["id"], "scheduled", "pending"):
                    self.redraw(d["id"])
                    self.tell_owner(f"I was off when this post was planned for {self.when(d['due'])}, so I didn't "
                                    "send it. Approve it to send it now, or skip it.",
                                    reply_parameters={"message_id": d["card_id"], "allow_sending_without_reply": True})
            elif self.store.move(d["id"], "scheduled", "sending") and self.deliver(d) == "Not sent":
                self.redraw(d["id"])

    # ---------- weekly summary ----------
    @staticmethod
    def week():
        """Changes every Monday at 09:00, computer time."""
        year, week, _ = (dt.datetime.now() - dt.timedelta(hours=9)).isocalendar()
        return f"{year}-{week}"

    def summary(self):
        rows = self.store.questions()
        if not rows:
            self.tell_owner("📊 Last 7 days: no important questions in the group.")
            return
        if not self.budget():
            return
        labels = [r["title"].split(" from ")[0] for r in rows]
        counts = "\n".join(f"{x}: {labels.count(x)}" for x in dict.fromkeys(labels))
        answered = sum(r["status"] == "sent" for r in rows)
        r = self.brain.weekly_summary([(x, row["question"]) for x, row in list(zip(labels, rows))[-80:]])
        self.tell_owner(f"📊 Last 7 days\n\nImportant questions: {len(rows)}, answered through me: {answered}\n{counts}"
                        f"\n\n{r.summary.strip()[:3000] if r else 'Claude could not write the summary.'}")

    def check_articles(self, asked=False):
        if not wiki.site():
            if asked:
                self.tell_owner("No article site is set. Add ARTICLE_SITE to .env to get drafts for new pages.")
            return
        with self.check_lock:
            urls = wiki.article_urls()
            if not urls:
                raise RuntimeError("empty sitemap")
            self.brain.refresh_index()
            if self.store.get("articles_ready") != "1":
                self.store.mark_seen(urls)
                self.store.set("articles_ready", "1")
                self.tell_owner(f"I know your {len(urls)} current wiki pages. "
                                "I'll draft a post when a new one appears.")
                return
            new = self.store.unseen(urls)
            if len(new) > 5:  # a reorganised wiki, not that many new articles
                self.store.mark_seen(new)
                self.tell_owner(f"{len(new)} new wiki pages appeared at once, so I didn't draft posts. "
                                "Use /post <link> for the ones you want to share:\n" + "\n".join(new[:15]))
                return
            for url in new:
                if not self.make_post("article", "📰 New article", f"Link: {url}\n\n{wiki.page_text(url)}"):
                    return
                self.store.mark_seen([url])
            if asked and not new:
                self.tell_owner("No new wiki articles.")

    # ---------- owner ----------
    def on_owner_message(self, m):
        text = (m.get("text") or "").strip()
        prompt_id = (m.get("reply_to_message") or {}).get("message_id")
        draft_id = self.store.get(f"edit:{prompt_id}") if prompt_id else None
        if draft_id and text:
            self.save_edit(int(draft_id), text)
            return
        cmd, arg = (text.split(None, 1) + ["", ""])[:2]
        cmd = cmd.split("@")[0].lower()
        if cmd == "/post" and arg:
            self.submit(self.post_from, arg)
        elif cmd == "/offer" and arg:
            self.submit(self.make_post, "offer", "🎁 Course offer", arg)
        elif cmd == "/linkedin" and arg:
            self.submit(self.linkedin_from, arg)
        elif cmd == "/linkedin" and self.metricool:
            self.submit(self.sync_linkedin, True)
        elif cmd == "/linkedin":
            self.tell_owner("Metricool isn't connected. Paste a post after the command, for example:\n"
                            "/linkedin 2026-12-18 09:00 Your post text")
        elif cmd == "/summary":
            self.submit(self.summary)
        elif cmd == "/check":
            self.submit(self.check_articles, True)
        elif cmd == "/leads":
            rows = self.store.leads()
            self.tell_owner("\n\n".join(f"{r['title']} ({r['status']})\n“{r['question'][:150]}”" for r in rows)
                            or "No possible sales in the last 7 days.")
        elif cmd == "/topics":
            names = "\n".join(self.store.topics(self.group).values())
            self.tell_owner((f"I can post in:\n{names}\n\n" if names else "I don't know any topics yet.\n\n")
                            + f"To add one, open it in the group and send /topic@{self.username}\n"
                              f"To remove it, send /topic@{self.username} off there.")
        elif cmd in ("/pause", "/resume"):
            self.store.set("paused", int(cmd == "/pause"))
            self.tell_owner("Paused. I'm not reading the group." if cmd == "/pause" else "Reading the group again.")
        elif cmd == "/status":
            self.tell_owner(f"{'Paused' if self.store.get('paused') == '1' else 'Reading the group'}\n"
                            f"Waiting for you: {self.store.count_pending()}\n"
                            f"Claude calls today: {self.store.calls_today()} of {self.call_limit}\n"
                            f"Metricool: {'connected' if self.metricool else 'not connected'}\n"
                            + "\n".join(f"⏰ {self.when(d['due'])} → {self.place(d) or 'General'}"
                                        for d in self.store.scheduled()))
        else:
            self.tell_owner(HELP)

    def save_edit(self, draft_id, text):
        d = self.store.draft(draft_id)
        if not d or d["status"] != "pending":
            self.tell_owner("That draft is already closed.")
            return
        if len(text) > 3400:
            self.tell_owner("That's too long to show with its buttons. Keep it under 3400 characters.")
            return
        # The old card loses its buttons, so only the newest version can be approved.
        self.close_card(d, "✏️ Replaced by your version below")
        lost = AD.search(d["body"] or "") and not AD.search(text)
        extra = "The advert label is missing. Add it before you approve." if lost else ""
        self.store.update_draft(draft_id, body=text, note=self.note(text, extra=extra), question=(d["question"] or "")[:300])
        self.send_card(draft_id)

    def on_button(self, q):
        if q["from"]["id"] != self.owner:
            self.tg.call("answerCallbackQuery", callback_query_id=q["id"])
            return
        action, draft_id, target = (q.get("data", "").split(":") + ["", ""])[:3]
        d = self.store.draft(int(draft_id)) if draft_id.isdigit() else None
        answer = None
        if not d or q.get("message", {}).get("message_id") != d["card_id"]:
            answer = "Already handled."
        elif d["status"] == "scheduled" and action == "open" and self.store.move(d["id"], "scheduled", "pending"):
            self.redraw(d["id"])
        elif d["status"] == "scheduled" and action == "now" and self.store.move(d["id"], "scheduled", "sending"):
            answer = self.deliver(d)
            if answer == "Not sent":
                self.redraw(d["id"])
        elif d["status"] != "pending":
            answer = "Already handled."
        elif action == "skip" and self.store.move(d["id"], "pending", "skipped"):
            self.close_card(d, "⏭ Skipped")
        elif action == "topic":
            self.tg.call("editMessageReplyMarkup", chat_id=self.owner, message_id=d["card_id"],
                         reply_markup=self.topic_buttons(d))
        elif action == "to" and target.isdigit():
            self.store.update_draft(d["id"], thread_id=int(target) or None)
            self.redraw(d["id"])
        elif action == "edit":
            p = self.tell_owner("Reply to this message with your version. You can still check it before it's sent.",
                                reply_markup={"force_reply": True})
            self.store.set(f"edit:{p['message_id']}", d["id"])
        elif action == "ok" and d["media"] and media.length(d["body"]) > media.CAPTION:
            answer = f"Too long. Text with media can have {media.CAPTION} characters. Tap Edit to shorten it."
        elif action == "ok" and d["body"] and (d["due"] or 0) > time.time():
            if self.store.move(d["id"], "pending", "scheduled"):
                self.redraw(d["id"])
                answer = "Scheduled"
        elif action == "ok" and d["body"] and self.store.move(d["id"], "pending", "sending"):
            answer = self.deliver(d)
        try:
            self.tg.call("answerCallbackQuery", callback_query_id=q["id"], text=answer)
        except TelegramError as e:
            log.info("Button answer skipped: %s", e)  # too old; harmless

    def deliver(self, d):
        reply = {"message_id": d["reply_to"], "allow_sending_without_reply": True} if d["reply_to"] else None
        try:
            if d["media"]:
                kind, file_id = d["media"].split(":", 1)
                self.tg.call("send" + kind.capitalize(), chat_id=self.group, caption=d["body"],
                             message_thread_id=d["thread_id"], **{kind: file_id})
            else:
                self.tg.call("sendMessage", chat_id=self.group, text=d["body"], reply_parameters=reply,
                             message_thread_id=d["thread_id"])
        except TelegramError as e:
            self.store.update_draft(d["id"], status="pending")
            self.tell_owner(f"Telegram refused to send it: {e}. The draft is still open.")
            return "Not sent"
        except TelegramUnclear:
            self.store.update_draft(d["id"], status="unclear")
            self.close_card(d, "❓ Connection lost while sending. Check the group before posting it again.")
            return "Check the group"
        self.store.update_draft(d["id"], status="sent")
        self.close_card(d, "✅ Sent")
        return "Sent"

    def on_topic_command(self, m, text):
        """The owner sends /topic inside a group topic to let posts go there, or /topic off to stop that."""
        arg = text.partition(" ")[2].strip()
        thread = m["message_thread_id"] if m.get("is_topic_message") else 0
        if arg.lower() == "off":
            self.store.drop_topic(self.group, thread)
            self.tell_owner("OK, I won't post in that topic.")
            return
        # Telegram attaches the topic's creation notice, which holds its name, to messages in the topic.
        made = (m.get("reply_to_message") or {}).get("forum_topic_created") or {}
        name = arg or made.get("name") or ("" if thread else "General")
        if not name:
            self.tell_owner(f"I couldn't read that topic's name. Send /topic@{self.username} and the name there.")
            return
        self.store.set_topic(self.group, thread, name)
        self.tell_owner(f"Added topic: {name}. You can delete your command in the group.")

    # ---------- main loop ----------
    def on_update(self, u):
        if "callback_query" in u:
            self.on_button(u["callback_query"])
            return
        m = u.get("message")
        if not m:
            return
        chat, sender = m["chat"], m.get("from", {}).get("id")
        text = (m.get("text") or "").strip()
        cmd, _, addressed = text.split(" ")[0].partition("@")
        is_id = cmd == "/id"
        if is_id and (not self.owner or sender == self.owner):
            name = "OWNER_ID" if chat["type"] == "private" else "GROUP_ID"
            self.tg.call("sendMessage", chat_id=chat["id"], text=f"{name}={chat['id']}",
                         message_thread_id=m.get("message_thread_id") if m.get("is_topic_message") else None)
        elif (self.ready and chat["id"] == self.group and cmd == "/topic" and sender == self.owner
              and addressed.lower() in ("", self.username.lower())):
            self.on_topic_command(m, text)
        elif self.ready and chat["id"] == self.group:
            self.on_group_message(m)
        elif self.ready and chat["id"] == self.owner:
            self.on_owner_message(m)

    def poll_once(self, timeout=50):
        if self.ready and time.time() >= self.next_check:
            self.next_check = time.time() + self.check_every
            self.store.purge()
            self.submit(self.check_articles)
        if self.ready:
            self.send_due()
            if self.inbox and any(self.inbox.glob("*.json")):
                self.submit(self.read_inbox)
            if self.metricool and time.time() >= self.next_sync:
                self.next_sync = time.time() + 3600
                self.submit(self.sync_linkedin)
            last, week = self.store.get("summary_week"), self.week()
            if last != week:
                self.store.set("summary_week", week)
                if last:  # the first run only notes the week
                    self.submit(self.summary)
        updates = self.tg.call("getUpdates", http_timeout=timeout + 15, timeout=timeout,
                               offset=int(self.store.get("offset", 0)),
                               allowed_updates=["message", "callback_query"])
        for u in updates:
            self.store.set("offset", u["update_id"] + 1)
            try:
                self.on_update(u)
            except Exception:
                log.exception("Update skipped")

    def run(self):
        while True:
            try:
                self.username = self.tg.call("getMe")["username"]
                log.info("Running as @%s", self.username)
                break
            except TelegramError as e:
                sys.exit(f"Telegram refused the bot token ({e}). Check TELEGRAM_BOT_TOKEN in .env.")
            except TelegramUnclear as e:
                log.warning("%s (trying again in 5 seconds)", e)
                time.sleep(5)
        if not self.ready:
            log.info("SETUP MODE: send /id to the bot privately and in your group, then fill in .env.")
        while True:
            try:
                self.poll_once()
            except (TelegramError, TelegramUnclear) as e:
                log.warning("%s (trying again in 5 seconds)", e)
                time.sleep(5)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    lock = only_copy(HERE / "bot.lock")  # kept until the bot stops
    if not lock:
        sys.exit("The bot is already running in another window. You can close this one.")
    load_env(HERE / ".env")
    env = os.environ.get
    if not env("TELEGRAM_BOT_TOKEN"):
        sys.exit("TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and fill it in.")
    owner, group = env("OWNER_ID"), env("GROUP_ID")
    if owner and group and not env("ANTHROPIC_API_KEY"):
        sys.exit("ANTHROPIC_API_KEY is missing in .env.")
    brain = Brain(make_client(), env("TRIAGE_MODEL", "claude-haiku-5-5"),
                  env("WRITER_MODEL", "claude-opus-5-5")) if owner and group else None
    keys = [env(k) for k in ("METRICOOL_TOKEN", "METRICOOL_USER_ID", "METRICOOL_BLOG_ID")]
    inbox = pathlib.Path.home() / env("BOT_FOLDER", ".telegram-bot") / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    Bot(Telegram(env("TELEGRAM_BOT_TOKEN")), brain, Store(HERE / "bot.db"),
        int(owner) if owner else None, int(group) if group else None,
        int(env("POST_TOPIC_ID")) if env("POST_TOPIC_ID") else None,
        int(env("MAX_CLAUDE_CALLS_PER_DAY", "100")), float(env("ARTICLE_CHECK_HOURS", "6")),
        metricool=Metricool(*keys) if all(keys) else None, inbox=inbox).run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
