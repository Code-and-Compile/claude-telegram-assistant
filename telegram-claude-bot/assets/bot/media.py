"""Loads the picture, GIF or video that belongs to a post."""
import pathlib
import struct
import urllib.parse
import urllib.request

KINDS = {".jpg": "photo", ".jpeg": "photo", ".png": "photo", ".webp": "photo", ".gif": "animation", ".mp4": "video"}
LIMIT_MB = {"photo": 10, "animation": 50, "video": 50}  # Telegram's limits for bots
CAPTION = 1024


class MediaError(Exception):
    """The message is shown to the owner."""


def load(place):
    """Returns (kind, file name, bytes) for a file on this computer or an https link."""
    web = place.startswith("https://")
    suffix = pathlib.PurePath(urllib.parse.urlsplit(place).path if web else place).suffix.lower()
    if suffix not in KINDS:
        raise MediaError(f"I can't send {suffix or 'this'} files, only MP4, GIF, JPG, PNG and WebP.")
    kind = KINDS[suffix]
    limit = LIMIT_MB[kind] * 1024 * 1024
    try:
        if web:
            with urllib.request.urlopen(place, timeout=120) as r:
                data = r.read(limit + 1)
        else:
            with open(place, "rb") as f:
                data = f.read(limit + 1)
    except (OSError, ValueError) as e:
        raise MediaError(f"I couldn't open the {kind} ({type(e).__name__}).") from None
    if len(data) > limit:
        raise MediaError(f"The {kind} is larger than Telegram's limit for bots ({LIMIT_MB[kind]} MB).")
    return kind, f"post{suffix}", data


def _boxes(data, start, end):
    while start + 8 <= end:
        size, name = struct.unpack_from(">I4s", data, start)
        head = 8
        if size == 1:
            size, head = struct.unpack_from(">Q", data, start + 8)[0], 16
        size = size or end - start
        if size < head:
            return
        yield name, start + head, min(start + size, end)
        start += size


def video_info(data):
    """Width, height and duration of an MP4. Without them, Telegram shows large videos as a square."""
    info = {}
    try:
        for name, a, b in _boxes(data, 0, len(data)):
            if name != b"moov":
                continue
            for name, c, d in _boxes(data, a, b):
                if name == b"mvhd":
                    scale, ticks = struct.unpack_from(">IQ" if data[c] else ">II", data, c + (20 if data[c] else 12))
                    info["duration"] = round(ticks / scale)
                elif name == b"trak":
                    for name, e, _ in _boxes(data, c, d):
                        if name == b"tkhd":
                            at = e + (52 if data[e] else 40)
                            turned = struct.unpack_from(">i", data, at)[0] == 0  # filmed upright on a phone
                            w, h = (x >> 16 for x in struct.unpack_from(">II", data, at + 36))
                            if w and h:
                                info["width"], info["height"] = (h, w) if turned else (w, h)
    except (struct.error, ZeroDivisionError, IndexError):
        return {}
    return info


def length(text):
    """Telegram counts most emoji as two characters."""
    return len(text.encode("utf-16-le")) // 2
