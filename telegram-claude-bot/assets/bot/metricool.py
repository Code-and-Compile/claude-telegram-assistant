"""Reads the LinkedIn posts scheduled in Metricool. It never changes anything there."""
import datetime as dt
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

MENTION = re.compile(r"@\[urn:[^|\]]*\|([^\]]*)\]")


class MetricoolError(Exception):
    """The message is safe to show: it never contains the token."""


class Metricool:
    def __init__(self, token, user_id, blog_id, base="https://app.metricool.com"):
        self._token, self._base = token, base
        self._ids = {"userId": user_id, "blogId": blog_id}

    def linkedin_posts(self, hours=48):
        """Posts due in the next `hours`, as {key: (due timestamp, text)}. An edited text gets a new key."""
        now = dt.datetime.now(dt.timezone.utc)
        end = now + dt.timedelta(hours=hours)
        query = urllib.parse.urlencode({
            **self._ids, "start": now.strftime("%Y-%m-%dT%H:%M:%S"), "end": end.strftime("%Y-%m-%dT%H:%M:%S"),
            "timezone": "UTC"})
        req = urllib.request.Request(f"{self._base}/api/v2/scheduler/posts?{query}",
                                     headers={"X-Mc-Auth": self._token, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                posts = json.load(r)["data"]
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise MetricoolError("Metricool refused the token. Check the METRICOOL_ lines in .env. "
                                     "API access needs Metricool's Advanced or Custom plan.") from None
            raise MetricoolError(f"Metricool returned an error ({e.code}).") from None
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise MetricoolError(f"I couldn't read your Metricool schedule ({type(e).__name__}).") from None
        found = {}
        for p in posts:
            if p.get("draft") or not any(x.get("network") == "linkedin" for x in p.get("providers", [])):
                continue
            when = p["publicationDate"]
            due = dt.datetime.fromisoformat(when["dateTime"]).replace(tzinfo=ZoneInfo(when["timezone"])).timestamp()
            text = p.get("text") or ""
            if p.get("firstCommentText"):
                text += f"\n\nFirst comment: {p['firstCommentText']}"
            text = MENTION.sub(r"\1", text).strip()
            if text and time.time() < due <= end.timestamp():
                found[f"li:{p['id']}:{hashlib.sha256(text.encode()).hexdigest()[:12]}"] = (due, text)
        return found
