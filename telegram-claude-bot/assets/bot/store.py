"""SQLite storage. Group messages are deleted after 2 days, drafts after 30."""
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS seen (url TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS topics (
  group_id INTEGER, thread_id INTEGER, name TEXT, PRIMARY KEY (group_id, thread_id));
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, msg_id INTEGER, thread_id INTEGER, user_id INTEGER, text TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS drafts (
  id INTEGER PRIMARY KEY, kind TEXT, status TEXT DEFAULT 'pending', title TEXT, question TEXT,
  body TEXT, note TEXT, reply_to INTEGER, thread_id INTEGER, card_id INTEGER, lead INTEGER DEFAULT 0, ts REAL);
"""


class Store:
    def __init__(self, path):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.executescript(SCHEMA)
            have = {r["name"] for r in self._db.execute("PRAGMA table_info(drafts)")}
            for column in ("due REAL", "source TEXT", "media TEXT"):  # added later; older databases lack them
                if column.split()[0] not in have:
                    self._db.execute(f"ALTER TABLE drafts ADD COLUMN {column}")

    def _run(self, sql, args=()):
        with self._lock, self._db:
            return self._db.execute(sql, args)

    def _all(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def get(self, key, default=None):
        rows = self._all("SELECT v FROM kv WHERE k=?", (key,))
        return rows[0]["v"] if rows else default

    def set(self, key, value):
        self._run("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, str(value)))

    @staticmethod
    def _calls_key():
        return "calls:" + time.strftime("%Y-%m-%d", time.gmtime())

    def calls_today(self):
        return int(self.get(self._calls_key(), 0))

    def take_call(self, limit):
        """Count one Claude call against today's limit. False when the limit is used up."""
        with self._lock:
            used = self.calls_today()
            if used >= limit:
                return False
            self.set(self._calls_key(), used + 1)
            return True

    def add_message(self, msg_id, thread_id, user_id, text):
        self._run("INSERT INTO messages (msg_id,thread_id,user_id,text,ts) VALUES (?,?,?,?,?)",
                  (msg_id, thread_id, user_id, text, time.time()))

    def context(self, msg_id, thread_id, n=8):
        rows = self._all(
            "SELECT * FROM messages WHERE msg_id<? AND thread_id IS ? ORDER BY msg_id DESC LIMIT ?",
            (msg_id, thread_id, n))
        return rows[::-1]

    def add_draft(self, **fields):
        fields["ts"] = time.time()
        marks = ",".join("?" * len(fields))
        return self._run(f"INSERT INTO drafts ({','.join(fields)}) VALUES ({marks})",
                         tuple(fields.values())).lastrowid

    def draft(self, draft_id):
        rows = self._all("SELECT * FROM drafts WHERE id=?", (draft_id,))
        return rows[0] if rows else None

    def update_draft(self, draft_id, **fields):
        self._run(f"UPDATE drafts SET {','.join(k + '=?' for k in fields)} WHERE id=?",
                  (*fields.values(), draft_id))

    def move(self, draft_id, old, new):
        """Change status only if it is still `old`, so a double tap cannot send twice."""
        return self._run("UPDATE drafts SET status=? WHERE id=? AND status=?",
                         (new, draft_id, old)).rowcount == 1

    def count_pending(self):
        return self._all("SELECT COUNT(*) c FROM drafts WHERE status='pending'")[0]["c"]

    def scheduled(self):
        return self._all("SELECT * FROM drafts WHERE status='scheduled' ORDER BY due")

    def upcoming_linkedin(self):
        return self._all("SELECT * FROM drafts WHERE source LIKE 'li:%' AND status IN ('pending','scheduled') "
                         "AND due>?", (time.time(),))

    def open_from(self, source):
        return self._all("SELECT * FROM drafts WHERE source=? AND status IN ('pending','scheduled')", (source,))

    def questions(self, days=7):
        return self._all("SELECT * FROM drafts WHERE kind='reply' AND ts>? ORDER BY ts", (time.time() - days * 86400,))

    def leads(self, days=7):
        return self._all("SELECT * FROM drafts WHERE lead=1 AND ts>? ORDER BY ts DESC LIMIT 15",
                         (time.time() - days * 86400,))

    # Thread 0 stands for the General topic, which has no thread number when posting.
    def topics(self, group_id):
        return {r["thread_id"]: r["name"] for r in
                self._all("SELECT * FROM topics WHERE group_id=? ORDER BY name", (group_id,))}

    def set_topic(self, group_id, thread_id, name):
        self._run("INSERT OR REPLACE INTO topics VALUES (?,?,?)", (group_id, thread_id, name))

    def drop_topic(self, group_id, thread_id):
        self._run("DELETE FROM topics WHERE group_id=? AND thread_id=?", (group_id, thread_id))

    def unseen(self, urls):
        return [u for u in urls if not self._all("SELECT 1 FROM seen WHERE url=?", (u,))]

    def mark_seen(self, urls):
        with self._lock, self._db:
            self._db.executemany("INSERT OR IGNORE INTO seen VALUES (?)", [(u,) for u in urls])

    def forget(self, url):
        self._run("DELETE FROM seen WHERE url=?", (url,))

    def purge(self):
        now = time.time()
        self._run("DELETE FROM messages WHERE ts<?", (now - 2 * 86400,))
        self._run("DELETE FROM drafts WHERE ts<? AND status<>'scheduled'", (now - 30 * 86400,))
