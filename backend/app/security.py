"""Tokens, hashing and ticket QR tokens."""

import base64
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.errors import unauthorized

JWT_ALG = "HS256"


# ------------------------------------------------------------------ JWT
def _encode(sub: str, kind: str, ttl: int) -> tuple[str, str, int]:
    s = get_settings()
    now = datetime.now(UTC)
    jti = uuid.uuid4().hex
    token = jwt.encode(
        {"sub": sub, "typ": kind, "jti": jti, "iat": now, "exp": now + timedelta(seconds=ttl)},
        s.jwt_secret,
        algorithm=JWT_ALG,
    )
    return token, jti, ttl


def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    token, _, ttl = _encode(str(user_id), "access", get_settings().access_token_ttl_seconds)
    return token, ttl


def create_refresh_token(user_id: uuid.UUID) -> tuple[str, str, int]:
    """Returns (token, jti, ttl). The jti is stored in Redis so it can be revoked."""
    return _encode(str(user_id), "refresh", get_settings().refresh_token_ttl_seconds)


def decode_token(token: str, expected_type: str) -> dict:
    """Verified claims; `sub` is guaranteed to be a UUID string. Anything else is a 401."""
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise unauthorized("Your session expired. Please sign in again.") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Your session is not valid. Please sign in again.") from None
    try:
        uuid.UUID(str(claims.get("sub")))
        valid = claims.get("typ") == expected_type and bool(claims.get("jti"))
    except ValueError:
        valid = False
    if not valid:
        raise unauthorized("Your session is not valid. Please sign in again.")
    return claims


# ------------------------------------------------------------------ OTP
def hash_otp(scope: str, code: str) -> str:
    """HMAC of a code, bound to what it was issued for (see services/auth.py), so Redis never holds the code."""
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{scope}:{code}".encode(), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ ticket QR tokens
# Format: Z1.<43-char base64url>, an HMAC-SHA256 (256 bits) over the ticket id and a random nonce,
# keyed with QR_SECRET: unguessable without the secret. The database stores only sha256(token)
# (to find the ticket when it is scanned) and the nonce, so the server can derive the token again
# to show it to the ticket's owner, but a database leak does not leak usable tokens.
TICKET_TOKEN_PREFIX = "Z1."
_TICKET_TOKEN = re.compile(r"^Z1\.[A-Za-z0-9_-]{43}$")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def derive_ticket_token(ticket_id: uuid.UUID, nonce: str) -> str:
    key = get_settings().qr_secret.encode()
    digest = hmac.new(key, b"ticket:" + ticket_id.bytes + nonce.encode(), hashlib.sha256).digest()
    return TICKET_TOKEN_PREFIX + _b64(digest)


def hash_ticket_token(token: str) -> str:
    """What Ticket.token_hash holds: sha256 hex of the token."""
    return hashlib.sha256(token.encode()).hexdigest()


def new_ticket_credentials(ticket_id: uuid.UUID) -> tuple[str, str]:
    """(token_nonce, token_hash) to store on a new Ticket row."""
    nonce = secrets.token_hex(16)
    return nonce, hash_ticket_token(derive_ticket_token(ticket_id, nonce))


def is_ticket_token(token: str) -> bool:
    """Cheap shape check so garbage never reaches the database."""
    return bool(_TICKET_TOKEN.match(token))
