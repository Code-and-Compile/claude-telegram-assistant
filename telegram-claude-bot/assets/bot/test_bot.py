"""End-to-end tests against local stand-ins for Telegram and Claude. Run: uv run python -m unittest -v"""
import datetime as dt
import json
import os
import pathlib
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anthropic

os.environ["ARTICLE_SITE"] = "https://wiki.example.com"
os.environ["ALLOWED_HOSTS"] = "example.com"
os.environ["ORG_DESCRIPTION"] = "Example School, an online school"

import bot as botmod
import media
import wiki
from brain import Brain
from metricool import Metricool, MetricoolError
from store import Store
from telegram import Telegram, TelegramError

OWNER, GROUP, MEMBER = 1, -100500, 42


class Fake(BaseHTTPRequestHandler):
    """Plays both api.telegram.org and api.anthropic.com."""
    def log_message(self, *a):
        pass

    def do_GET(self):  # Metricool
        s = self.server
        ok = self.headers.get("X-Mc-Auth") == "M" and "userId=7&blogId=8&" in self.path
        raw = json.dumps({"data": s.planned}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        s = self.server
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if "multipart" in self.headers["Content-Type"]:
            parts = raw.split(b"--" + self.headers["Content-Type"].split("boundary=")[1].encode())[1:-1]
            body = {}
            for part in parts:
                head, _, value = part.partition(b"\r\n\r\n")
                body[head.split(b'name="')[1].split(b'"')[0].decode()] = value[:-2]
            body["chat_id"] = int(body["chat_id"])
        else:
            body = json.loads(raw)
        code = 200
        if self.path.startswith("/v1/messages"):
            s.claude.append((body, dict(self.headers)))
            fields = body["output_config"]["format"]["schema"]["properties"]
            answer = s.triage if "category" in fields else s.reply if "reply" in fields else (
                {"summary": "Themes"} if "summary" in fields else s.post)
            out = {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
                   "content": [] if s.refuse else [{"type": "text", "text": json.dumps(answer)}],
                   "stop_reason": "refusal" if s.refuse else "end_turn", "stop_sequence": None,
                   "usage": {"input_tokens": 10, "output_tokens": 5}}
        else:
            method = self.path.rsplit("/", 1)[1]
            if method == "getUpdates":
                out = {"ok": True, "result": [u for u in s.updates if u["update_id"] >= body["offset"]]}
            elif method == "sendMessage" and body["chat_id"] == GROUP and s.group_fails:
                code, out = s.group_fails, {"ok": False, "description": "not enough rights"}
            else:
                s.msg_id += 1
                s.calls.append((method, body, s.msg_id))
                out = {"ok": True, "result": {"message_id": s.msg_id}}
                if method == "sendVideo":
                    out["result"]["video"] = {"file_id": "VID"}
                elif method == "sendPhoto":
                    out["result"]["photo"] = [{"file_id": "small"}, {"file_id": "BIG"}]
        raw = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class BotTest(unittest.TestCase):
    def setUp(self):
        s = self.s = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        s.claude, s.calls, s.updates, s.msg_id, s.group_fails, s.refuse = [], [], [], 1000, 0, False
        s.planned = []
        s.triage = {"category": "buying_interest"}
        s.reply = {"reply": "PRO is €19 per month: https://example.com/pro",
                   "confident": True, "note_to_owner": ""}
        s.post = {"post": "New guide", "topic": ""}
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        base = self.base = f"http://127.0.0.1:{s.server_port}"
        self.pages = [f"{wiki.site()}/a", f"{wiki.site()}/b"]
        saved = wiki.fetch
        self.addCleanup(setattr, wiki, "fetch", saved)
        wiki.fetch = self.fake_fetch
        client = anthropic.Anthropic(api_key="test", base_url=base, max_retries=0)
        self.store = Store(":memory:")
        self.bot = botmod.Bot(Telegram("T", base), Brain(client, "claude-opus-5-5", "claude-opus-5-5"),
                              self.store, OWNER, GROUP)
        self.bot.brain.courses = "PRO: €19 per month. https://example.com/pro"
        self.bot.next_check = float("inf")
        self.n = 0

    def fake_fetch(self, url):
        if url.endswith("sitemap.xml"):
            return "".join(f"<url><loc>{u}</loc></url>" for u in self.pages)
        return "notes for crawlers\n# Title\nArticle text" if url.endswith(".md") else "- [A](https://x/a.md): a"

    def feed(self, **update):
        self.n += 1
        self.s.updates = [{"update_id": self.n, **update}] if update else []
        self.bot.poll_once(timeout=0)
        self.bot.pool.shutdown(wait=True)  # let background work finish
        self.bot.pool = botmod.ThreadPoolExecutor(2)

    def say(self, text, user=MEMBER, chat=GROUP, **kw):
        self.feed(message={"message_id": self.n + 1, "text": text,
                           "chat": {"id": chat, "type": "private" if chat > 0 else "supergroup"},
                           "from": {"id": user, "first_name": "Asha"}, **kw})

    def tap(self, data, user=OWNER, card=None):
        d = self.store.draft(int(data.split(":")[1]))
        self.feed(callback_query={"id": "q", "from": {"id": user}, "data": data,
                                  "message": {"message_id": card or (d["card_id"] if d else 0)}})

    def sent(self, chat):
        return [b for m, b, _ in self.s.calls if m == "sendMessage" and b["chat_id"] == chat]

    def test_question_becomes_card_and_is_sent_once_after_approval(self):
        self.say("How much is the PRO membership?")
        self.assertEqual(self.sent(GROUP), [])
        card = self.sent(OWNER)[0]
        self.assertIn("Possible sale from Asha", card["text"])
        self.assertNotIn("⚠️", card["text"])
        self.tap("ok:1")
        self.tap("ok:1")
        out = self.sent(GROUP)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["reply_parameters"]["message_id"], 1)

    def test_request_to_claude(self):
        self.say("How much is the PRO membership?")
        self.assertEqual(len(self.s.claude), 2)
        for body, headers in self.s.claude:
            self.assertEqual(body["fallbacks"], "default")
            self.assertIn("server-side-fallback-2026-07-01", headers.get("anthropic-beta", ""))
            self.assertNotIn("Asha", json.dumps(body))
            self.assertNotIn("tools", body)
            self.assertIn("Example School", json.dumps(body["system"]))
            self.assertNotIn("{ORG}", json.dumps(body["system"]))
        self.assertEqual(self.s.claude[0][0]["output_config"]["effort"], "low")

    def test_wiki_list_is_sent_only_when_useful(self):
        self.say("How much is the PRO membership?")
        self.assertNotIn("<wiki_index>\\n", json.dumps(self.s.claude[-1][0]))
        self.s.triage = {"category": "technical_question"}
        self.say("Why is my PLC in stop mode?")
        self.assertIn("<wiki_index>\\n", json.dumps(self.s.claude[-1][0]))

    def test_chatter_is_ignored(self):
        self.s.triage = {"category": "ignore"}
        self.say("Good morning everyone")
        self.assertEqual((len(self.s.claude), self.s.calls), (1, []))
        self.say("ok")
        self.say("My own long message here", user=OWNER)
        self.assertEqual(len(self.s.claude), 1)

    def test_members_cannot_control_the_bot(self):
        self.say("How much is the PRO membership?")
        self.tap("ok:1", user=MEMBER)
        self.say("/offer everything is free", user=MEMBER, chat=MEMBER)
        self.say("/id", user=MEMBER, chat=MEMBER)
        self.assertEqual(self.sent(GROUP) + self.sent(MEMBER), [])
        self.assertEqual(len(self.s.claude), 2)

    def test_edit_needs_approval_and_retires_old_card(self):
        self.say("How much is the PRO membership?")
        old = self.store.draft(1)["card_id"]
        self.tap("edit:1")
        prompt = self.s.calls[-2][2]
        self.say("My own answer", user=OWNER, chat=OWNER, reply_to_message={"message_id": prompt})
        self.assertEqual(self.sent(GROUP), [])
        self.tap("ok:1", card=old)
        self.assertEqual(self.sent(GROUP), [])
        self.tap("ok:1")
        self.assertEqual(self.sent(GROUP)[0]["text"], "My own answer")

    def test_invented_price_and_link_are_flagged(self):
        self.s.reply = {"reply": "Only €9.99! https://evil.example/x", "confident": False, "note_to_owner": "Check."}
        self.say("Any discount on PRO today?")
        text = self.sent(OWNER)[0]["text"]
        for part in ("Check this price: €9.99", "Unknown link: https://evil.example/x", "Not sure"):
            self.assertIn(part, text)

    def test_refusal_still_reaches_owner(self):
        self.s.refuse = True
        self.say("How do I reset this PLC password?")
        card = self.sent(OWNER)[0]
        self.assertIn("No draft", card["text"])
        self.assertNotIn("Approve", json.dumps(card["reply_markup"], ensure_ascii=False))

    def test_failed_send(self):
        self.say("How much is the PRO membership?")
        self.s.group_fails = 400
        self.tap("ok:1")
        self.assertEqual(self.store.draft(1)["status"], "pending")
        self.s.group_fails = 502  # unclear: must not be sent again by itself
        self.tap("ok:1")
        self.assertEqual(self.store.draft(1)["status"], "unclear")

    def test_new_articles(self):
        self.say("/check", user=OWNER, chat=OWNER)
        self.assertEqual(len(self.s.claude), 0)  # first run only learns what exists
        self.pages.append(f"{wiki.site()}/new")
        self.say("/check", user=OWNER, chat=OWNER)
        self.say("/check", user=OWNER, chat=OWNER)
        self.assertEqual(len(self.s.claude), 1)
        self.assertNotIn("notes for crawlers", json.dumps(self.s.claude[0][0]))
        self.pages += [f"{wiki.site()}/n{i}" for i in range(9)]
        self.say("/check", user=OWNER, chat=OWNER)
        self.assertEqual(len(self.s.claude), 1)

    def test_topics(self):
        def add(name, thread, user=OWNER, text="/topic"):
            self.say(text, user=user, message_thread_id=thread, is_topic_message=True,
                     reply_to_message={"message_id": thread, "forum_topic_created": {"name": name}})
        add("IIoT", 12)
        add("Courses offers", 13)
        add("Spam", 14, user=MEMBER)
        add("Other bot", 15, text="/topic@SomeOtherBot")
        self.say("/topic", user=OWNER)
        self.assertEqual(self.store.topics(GROUP), {12: "IIoT", 13: "Courses offers", 0: "General"})
        self.s.post = {"post": "MQTT tip", "topic": "iiot"}
        self.say("/post MQTT", user=OWNER, chat=OWNER)
        self.assertIn("Courses offers", json.dumps(self.s.claude[0][0]))
        self.assertIn("Goes to: IIoT", self.sent(OWNER)[-1]["text"])
        self.tap("topic:1")
        self.assertIn("to:1:13", json.dumps(self.s.calls[-2][1]))
        self.tap("to:1:13")
        self.assertIn("Goes to: Courses offers", self.s.calls[-2][1]["text"])
        self.assertIn("ok:1", json.dumps(self.s.calls[-2][1]["reply_markup"]))
        self.assertEqual(self.sent(GROUP), [])
        self.tap("ok:1")
        self.assertEqual(self.sent(GROUP)[-1]["message_thread_id"], 13)
        self.say("/post MQTT", user=OWNER, chat=OWNER)
        self.tap("to:2:0")
        self.tap("ok:2")
        self.assertNotIn("message_thread_id", self.sent(GROUP)[-1])
        add("IIoT", 12, text="/topic off")
        self.assertNotIn(12, self.store.topics(GROUP))

    def plan(self, hours=24, text="Post @[urn:li:organization:1|Advantech] #PLC", network="linkedin", **kw):
        when = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)
        return {"id": 5, "text": text, "firstCommentText": "https://youtu.be/x", "providers": [{"network": network}],
                "draft": False, "publicationDate": {"dateTime": when.astimezone(botmod.dt.timezone(
                    dt.timedelta(hours=1))).strftime("%Y-%m-%dT%H:%M:%S"), "timezone": "Etc/GMT-1"}, **kw}

    def sync(self):
        self.bot.metricool = Metricool("M", 7, 8, self.base)
        self.bot.next_sync = 0
        self.feed()

    def test_linkedin_post_is_scheduled_and_sent_once(self):
        self.s.planned = [self.plan(), self.plan(network="instagram"), self.plan(draft=True), self.plan(hours=90)]
        self.sync()
        self.sync()
        self.assertEqual(len(self.s.claude), 1)
        asked = json.dumps(self.s.claude[0][0]["messages"])
        self.assertIn("Post Advantech", asked)
        self.assertIn("https://youtu.be/x", asked)
        self.assertNotIn("urn:li", asked)
        d = self.store.draft(1)
        self.assertAlmostEqual(d["due"], time.time() + 86400, delta=60)
        self.tap("ok:1")
        self.assertEqual((self.store.draft(1)["status"], self.sent(GROUP)), ("scheduled", []))
        self.s.planned = [self.plan(hours=20)]  # moved in Metricool: keeps the approval, takes the new time
        self.sync()
        self.assertAlmostEqual(self.store.draft(1)["due"], time.time() + 72000, delta=60)
        self.assertEqual(self.store.draft(1)["status"], "scheduled")
        self.store.update_draft(1, due=time.time() - 60)
        self.feed()
        self.feed()
        self.assertEqual([b["text"] for b in self.sent(GROUP)], ["New guide"])

    def test_linkedin_change_needs_new_approval(self):
        self.s.planned = [self.plan()]
        self.sync()
        self.tap("ok:1")
        self.s.planned = [self.plan(text="Corrected text")]
        self.sync()
        self.assertEqual([self.store.draft(i)["status"] for i in (1, 2)], ["skipped", "pending"])
        self.bot.metricool = Metricool("wrong", 7, 8, self.base)
        with self.assertRaises(MetricoolError):
            self.bot.metricool.linkedin_posts()
        self.bot.next_sync = 0
        self.feed()  # an error must not close open drafts
        self.assertEqual(self.store.draft(2)["status"], "pending")
        self.assertIn("refused the token", self.sent(OWNER)[-1]["text"])

    def test_unapproved_late_reopened_and_failed_posts(self):
        self.s.planned = [self.plan()]
        self.sync()
        self.store.update_draft(1, due=time.time() - 60)
        self.feed()
        self.assertEqual(self.sent(GROUP), [])  # due, but never approved
        self.store.update_draft(1, due=time.time() + 600)
        self.tap("ok:1")
        self.tap("open:1")
        self.assertEqual(self.store.draft(1)["status"], "pending")
        self.tap("ok:1")
        self.store.update_draft(1, due=time.time() - 7 * 3600)
        self.feed()
        self.assertEqual((self.store.draft(1)["status"], self.sent(GROUP)), ("pending", []))
        self.store.update_draft(1, due=time.time() + 600)
        self.tap("ok:1")
        self.s.group_fails = 400
        self.tap("now:1")
        self.assertEqual(self.store.draft(1)["status"], "pending")
        self.s.group_fails = 0
        self.tap("ok:1")
        self.tap("now:1")
        self.assertEqual(len(self.sent(GROUP)), 1)

    def test_pasted_linkedin_post(self):
        self.say("/linkedin 2020-01-01 09:00 Old", user=OWNER, chat=OWNER)
        self.assertIn("already passed", self.sent(OWNER)[-1]["text"])
        when = dt.datetime.now() + dt.timedelta(days=2)
        self.say(f"/linkedin {when:%Y-%m-%d %H:%M}\nAnzeige | Hello", user=OWNER, chat=OWNER)
        card = self.sent(OWNER)[-1]["text"]
        self.assertIn("advert label is missing", card)
        self.assertIn(f"{when:%H:%M}", card)
        self.tap("ok:1")
        self.assertEqual(self.store.draft(1)["status"], "scheduled")

    def drop(self, data):
        f = self.bot.inbox / "p.json"
        f.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        os.utime(f, (time.time() - 5,) * 2)
        self.feed()

    def test_inbox(self):
        self.bot.inbox = pathlib.Path(tempfile.mkdtemp())
        due = (dt.datetime.now() + dt.timedelta(days=3)).replace(microsecond=0)
        self.drop({"id": "457", "due": due.isoformat(), "text": "Hi @[urn:li:organization:1|Advantech] 🧰"})
        self.assertEqual(list(self.bot.inbox.iterdir()), [])
        self.assertIn("Hi Advantech 🧰", self.s.claude[0][0]["messages"][0]["content"])
        self.assertEqual(self.store.draft(1)["due"], due.timestamp())
        self.assertEqual(self.sent(GROUP), [])
        self.tap("ok:1")
        self.drop({"id": "457", "due": due.isoformat(), "text": "New text"})  # an edit needs approval again
        self.assertEqual([self.store.draft(i)["status"] for i in (1, 2)], ["skipped", "pending"])
        self.drop({"id": "457", "cancel": True})
        self.assertEqual((self.store.draft(2)["status"], len(self.s.claude)), ("skipped", 2))
        self.drop("not json")
        self.assertIn("couldn't read", self.sent(OWNER)[-1]["text"])
        self.assertEqual([f.name for f in self.bot.inbox.iterdir()], ["p.bad"])
        self.bot.call_limit = 0
        self.drop({"id": "9", "due": due.isoformat(), "text": "Later"})
        self.assertTrue((self.bot.inbox / "p.json").exists())

    def test_finished_post_from_claude(self):
        self.bot.inbox = pathlib.Path(tempfile.mkdtemp())
        self.store.set_topic(GROUP, 12, "IIoT")
        self.store.set_topic(GROUP, 0, "General")
        self.bot.topic = 99
        self.drop({"id": "a", "ready": True, "topic": "iiot", "text": "Final text"})
        self.drop({"id": "b", "ready": True, "topic": "General", "text": "Hello all"})
        self.drop({"id": "c", "ready": True, "topic": "Nope", "text": "Where?"})
        self.assertEqual([self.store.draft(i)["thread_id"] for i in (1, 2, 3)], [12, None, 99])
        self.assertIn("don't know the topic", self.sent(OWNER)[-1]["text"])
        self.assertEqual((self.s.claude, self.sent(GROUP)), ([], []))
        self.tap("ok:1")
        self.assertEqual((self.sent(GROUP)[0]["text"], self.sent(GROUP)[0]["message_thread_id"]), ("Final text", 12))

    def test_video_info(self):
        def box(name, body):
            return (len(body) + 8).to_bytes(4, "big") + name + body
        size = (1080 << 16).to_bytes(4, "big") + (1920 << 16).to_bytes(4, "big")
        for first, want in ((1 << 16, (1080, 1920)), (0, (1920, 1080))):
            tkhd = box(b"tkhd", bytes(40) + first.to_bytes(4, "big") + bytes(32) + size)
            mvhd = box(b"mvhd", bytes(12) + (1000).to_bytes(4, "big") + (20400).to_bytes(4, "big"))
            info = media.video_info(box(b"mdat", b"x" * 9) + box(b"moov", mvhd + box(b"trak", tkhd)))
            self.assertEqual(info, {"duration": 20, "width": want[0], "height": want[1]})
        self.assertEqual(media.video_info(b"not a video at all"), {})

    def test_media(self):
        box = self.bot.inbox = pathlib.Path(tempfile.mkdtemp())
        files = pathlib.Path(tempfile.mkdtemp())
        clip = bytes(range(256)) * 9 + b"\r\n--x\r\n"
        (files / "reel.mp4").write_bytes(clip)
        (files / "pic.PNG").write_bytes(b"png")
        self.drop({"id": "a", "ready": True, "text": "Watch this", "media": str(files / "reel.mp4")})
        first = self.s.calls[0]
        self.assertEqual((first[0], first[1]["chat_id"], first[1]["video"]), ("sendVideo", OWNER, clip))
        self.assertIn("Sent together with the video", self.sent(OWNER)[-1]["text"])
        self.tap("ok:1")
        group = [(m, b) for m, b, _ in self.s.calls if b.get("chat_id") == GROUP]
        self.assertEqual(group, [("sendVideo", {"chat_id": GROUP, "caption": "Watch this", "video": "VID"})])
        self.drop({"id": "b", "text": "LinkedIn text", "media": str(files / "pic.PNG")})
        self.assertIn("850 characters", self.s.claude[-1][0]["messages"][0]["content"])
        self.assertEqual(self.store.draft(2)["media"], "photo:BIG")
        self.store.update_draft(2, body="🧰" * 600)  # 1200 as Telegram counts
        self.tap("ok:2")
        self.assertEqual(self.store.draft(2)["status"], "pending")
        for bad, why in ((str(files / "gone.mp4"), "couldn't open"), (str(files / "x.exe"), "can't send .exe")):
            self.drop({"id": bad[-5:], "ready": True, "text": "Text", "media": bad})
            self.assertIn(why, self.sent(OWNER)[-1]["text"])
        media.LIMIT_MB["video"] = 0
        self.addCleanup(media.LIMIT_MB.update, video=50)
        self.drop({"id": "big", "ready": True, "text": "Text", "media": str(files / "reel.mp4")})
        self.assertIn("larger than", self.sent(OWNER)[-1]["text"])
        self.assertIsNone(self.store.draft(5)["media"])
        self.assertEqual(list(box.iterdir()), [])

    def test_weekly_summary(self):
        self.feed()
        self.assertEqual(self.s.calls, [])  # first run only notes the week
        self.say("How much is the PRO membership?")
        self.store.set("summary_week", "2020-1")
        self.feed()
        self.feed()
        found = [b["text"] for b in self.sent(OWNER) if "Last 7 days" in b["text"]]
        self.assertEqual(len(found), 1)
        self.assertIn("Important questions: 1", found[0])
        self.assertNotIn("Asha", json.dumps(self.s.claude[-1][0]))
        self.assertEqual(self.sent(GROUP), [])

    def test_old_database_gets_new_columns(self):
        import sqlite3
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE drafts (id INTEGER PRIMARY KEY, kind TEXT, status TEXT, ts REAL)")
        db.execute("INSERT INTO drafts VALUES (1,'post','sent',1)")
        db.commit()
        db.close()
        self.assertIsNone(Store(path).draft(1)["due"])

    def test_limit_pause_and_bad_link(self):
        self.bot.call_limit = 1
        self.say("How much is the PRO membership?")
        self.say("And how long is access?")
        self.assertEqual(len(self.s.claude), 1)
        self.assertEqual(sum("Daily limit" in b["text"] for b in self.sent(OWNER)), 1)
        self.bot.call_limit = 99
        self.say("/pause", user=OWNER, chat=OWNER)
        self.say("How much is the PRO membership?")
        self.say("/post https://other.example/x", user=OWNER, chat=OWNER)
        self.assertEqual(len(self.s.claude), 1)

    def test_without_article_site(self):
        os.environ["ARTICLE_SITE"] = ""
        self.addCleanup(os.environ.__setitem__, "ARTICLE_SITE", "https://wiki.example.com")
        self.assertEqual(wiki.index(), "")
        self.assertTrue(wiki.allowed("https://example.com/x"))
        self.assertFalse(wiki.allowed("https://other.example/x"))
        self.say("/check", user=OWNER, chat=OWNER)
        self.assertIn("ARTICLE_SITE", self.sent(OWNER)[-1]["text"])
        self.assertEqual(self.s.claude, [])

    def test_only_one_copy_runs(self):
        path = pathlib.Path(tempfile.mkdtemp()) / "bot.lock"
        first = botmod.only_copy(path)
        self.assertIsNotNone(first)
        self.assertIsNone(botmod.only_copy(path))
        first.close()
        again = botmod.only_copy(path)
        self.assertIsNotNone(again)
        again.close()

    def test_token_not_in_errors(self):
        with self.assertRaises(TelegramError) as e:
            self.s.group_fails = 403
            self.bot.tg.call("sendMessage", chat_id=GROUP, text="x")
        self.assertNotIn("botT", str(e.exception))


if __name__ == "__main__":
    unittest.main()
