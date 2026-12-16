"""Reads your public site: the article list, article text and the page index.

ARTICLE_SITE (optional) is the site whose new pages become post drafts. It needs a /sitemap.xml.
ALLOWED_HOSTS lists the other sites of yours that /post may read."""
import os
import re
import urllib.parse
import urllib.request


def site():
    return os.environ.get("ARTICLE_SITE", "").strip().rstrip("/")


def hosts():
    names = {h.strip().lower() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()}
    return names | ({urllib.parse.urlsplit(site()).hostname} if site() else set())


def allowed(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in hosts()


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (telegram-bot)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(2_000_000).decode("utf-8", "replace")


def article_urls():
    return re.findall(r"<loc>\s*(https://[^<\s]+)\s*</loc>", fetch(site() + "/sitemap.xml"))


def page_text(url, limit=15000):
    url = url.split("#")[0].split("?")[0].rstrip("/")
    text = ""
    if site() and url.startswith(site() + "/"):
        try:
            text = fetch(url + ".md")  # documentation sites such as Mintlify and GitBook offer this
        except OSError:
            pass
        if text.lstrip().startswith("<"):
            text = ""  # a web page, not Markdown
    if text:
        # Some sites put notes for AI crawlers above the article's own title.
        start = re.search(r"(?m)^# ", text)
        text = text[start.start():] if start else text
    else:
        text = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", "", fetch(url))
        text = re.sub(r"\s*\n\s*", "\n", re.sub(r"<[^>]+>", "\n", text))
    return text[:limit]


def index():
    """One line per page: title, link and summary. Without llms.txt, only the links."""
    if not site():
        return ""
    try:
        return re.sub(r"(/index)?\.md\)", ")", fetch(site() + "/llms.txt"))[:60000]
    except OSError:
        return "\n".join(article_urls())[:60000]
