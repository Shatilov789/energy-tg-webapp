"""Short-lived download links for stage photos and documents.

The app normally fetches files with its auth header, but a download handed to Telegram
(WebApp.downloadFile) or to an outside browser cannot carry that header. So a signed-in user asks
for a link: a token that names the file and the user, expires after settings.download_link_seconds,
and is signed with settings.app_secret_key. The download itself checks the signature, the time,
that the user is still active and that the file is still there.
"""

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from enum import StrEnum

from backend.app.core.config import settings


class FileKind(StrEnum):
    PHOTO = "photo"
    DOCUMENT = "document"


class InvalidLink(Exception):
    """The token is damaged, forged or expired."""


@dataclass(frozen=True)
class LinkTarget:
    kind: FileKind
    file_id: int
    user_id: int


def make_token(kind: FileKind, file_id: int, user_id: int, *, now: float | None = None) -> str:
    expires = int((now if now is not None else time.time()) + settings.download_link_seconds)
    payload = _b64(json.dumps({"k": kind.value, "f": file_id, "u": user_id, "e": expires}, separators=(",", ":")))
    return f"{payload}.{_sign(payload)}"


def read_token(token: str, *, now: float | None = None) -> LinkTarget:
    payload, _, signature = token.partition(".")
    if not payload or not hmac.compare_digest(signature, _sign(payload)):
        raise InvalidLink("signature")
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        target = LinkTarget(kind=FileKind(data["k"]), file_id=int(data["f"]), user_id=int(data["u"]))
        expires = int(data["e"])
    except (ValueError, KeyError, TypeError) as exc:
        raise InvalidLink("payload") from exc
    if (now if now is not None else time.time()) > expires:
        raise InvalidLink("expired")
    return target


def _sign(payload: str) -> str:
    # The key is used for this purpose only, so a token cannot be mistaken for any other signature.
    key = hashlib.sha256(b"download-link:" + settings.app_secret_key.encode()).digest()
    return _b64(hmac.new(key, payload.encode(), hashlib.sha256).digest())


def _b64(data: str | bytes) -> str:
    raw = data.encode() if isinstance(data, str) else data
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
