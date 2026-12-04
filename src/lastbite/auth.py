"""Password hashing and signed login tokens, using only the standard library."""

import base64
import hashlib
import hmac
import json
import secrets
import time

from lastbite.config import settings

ITERATIONS = 200_000
TOKEN_HOURS = 24 * 7


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2${ITERATIONS}${salt}${digest}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
    except ValueError:
        return False
    attempt = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(attempt, digest)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def make_token(owner_id: int, secret: str | None = None, now: float | None = None) -> str:
    payload = _b64(json.dumps({"sub": owner_id, "exp": int((now or time.time()) + TOKEN_HOURS * 3600)}).encode())
    sig = _b64(hmac.new((secret or settings.secret).encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str, secret: str | None = None, now: float | None = None) -> int | None:
    """The owner id in a valid, unexpired token, else None."""
    try:
        payload, sig = token.split(".")
    except ValueError:
        return None
    expected = _b64(hmac.new((secret or settings.secret).encode(), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    data = json.loads(_unb64(payload))
    if data["exp"] < (now or time.time()):
        return None
    return int(data["sub"])
