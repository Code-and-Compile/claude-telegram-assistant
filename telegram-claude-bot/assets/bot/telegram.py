"""Minimal Telegram Bot API client."""
import json
import urllib.error
import urllib.request
import uuid


class TelegramError(Exception):
    """Telegram answered and refused the request, so nothing was sent."""


class TelegramUnclear(Exception):
    """No usable answer. A message may or may not have been sent."""


class Telegram:
    def __init__(self, token, base="https://api.telegram.org"):
        self._url = f"{base}/bot{token}/"

    def call(self, method, http_timeout=30, upload=None, **params):
        """`upload` is (field, file name, bytes) for sending a file."""
        params = {k: v for k, v in params.items() if v is not None}
        body, kind = json.dumps(params).encode(), "application/json"
        if upload:
            field, name, data = upload
            edge = uuid.uuid4().hex
            head = "".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'
                           f'{v if isinstance(v, str) else json.dumps(v)}\r\n' for k, v in params.items())
            head += (f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n")
            body, kind = head.encode() + data + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"
        req = urllib.request.Request(self._url + method, data=body, headers={"Content-Type": kind})
        # The URL contains the bot token, so error texts never include it.
        try:
            with urllib.request.urlopen(req, timeout=http_timeout) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                detail = json.load(e).get("description", "")
            except Exception:
                detail = ""
            kind = TelegramUnclear if e.code >= 500 else TelegramError
            raise kind(f"{method}: HTTP {e.code} {detail}".strip()) from None
        except (OSError, ValueError) as e:
            raise TelegramUnclear(f"{method}: {type(e).__name__}") from None
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description', 'unknown error')}")
        return data["result"]
