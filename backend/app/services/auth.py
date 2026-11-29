"""OTP login for phone and email, adding a missing identifier to an account, and refresh-token rotation.

Codes live in Redis as an HMAC (never the code itself) with a 5 minute expiry and at most 5 attempts.
Login codes are scoped to the identifier alone; "add a phone/email to my account" codes are also scoped
to the account asking, so a code issued for one purpose cannot be spent on the other.
"""

import secrets
import uuid

import structlog
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import AppError, bad_request, unauthorized
from app.models import User, UserRole
from app.ratelimit import hit
from app.security import create_access_token, create_refresh_token, decode_token, hash_otp
from app.services import messaging

log = structlog.get_logger()


def _scope(identifier: str, user_id: uuid.UUID | None) -> str:
    return identifier if user_id is None else f"link:{user_id}:{identifier}"


async def request_otp(redis: Redis, channel: str, identifier: str, *, user_id: uuid.UUID | None = None) -> int:
    """Create and send a code. Returns the code lifetime in seconds."""
    s = get_settings()
    # Per-identifier limit stops someone spamming a victim's phone from many IPs (login and "add phone" share it).
    await hit(redis, f"otp_send:{identifier}", s.otp_send_limit, s.otp_send_window_seconds)

    scope = _scope(identifier, user_id)
    key = f"otp:{scope}"
    code = f"{secrets.randbelow(1_000_000):06d}"
    async with redis.pipeline(transaction=True) as pipe:  # all or nothing, so a code never lacks its expiry
        pipe.delete(key)
        pipe.hset(key, mapping={"hash": hash_otp(scope, code), "attempts": 0})
        pipe.expire(key, s.otp_ttl_seconds)
        await pipe.execute()

    text = f"Your ZOURE code is {code}. It expires in {s.otp_ttl_seconds // 60} minutes."
    if channel == "phone":
        await messaging.send_sms(identifier, text)
    else:
        await messaging.send_email(identifier, "Your ZOURE sign-in code", text)
    return s.otp_ttl_seconds


async def verify_otp(redis: Redis, identifier: str, code: str, *, user_id: uuid.UUID | None = None) -> None:
    """Spend a code. Raises 400 otp_expired / otp_invalid or 429 otp_locked."""
    s = get_settings()
    scope = _scope(identifier, user_id)
    key = f"otp:{scope}"

    dev_code = s.dev_otp  # only set in development
    if dev_code and secrets.compare_digest(code.encode(), dev_code.encode()):
        await redis.delete(key)
        return

    attempts = await redis.hincrby(key, "attempts", 1)
    stored = await redis.hget(key, "hash")
    if stored is None:  # never requested, expired or already used
        await redis.delete(key)  # drop the stray counter hincrby just created
        raise bad_request("otp_expired", "That code has expired. Request a new one.")

    if attempts > s.otp_max_attempts:
        await redis.delete(key)
        raise AppError(429, "otp_locked", "Too many wrong codes. Request a new code.")

    if not secrets.compare_digest(stored.encode(), hash_otp(scope, code).encode()):
        left = s.otp_max_attempts - attempts
        if left <= 0:
            await redis.delete(key)
            raise AppError(429, "otp_locked", "Too many wrong codes. Request a new code.")
        raise bad_request("otp_invalid", f"That code is not right. {left} {'try' if left == 1 else 'tries'} left.")

    if await redis.delete(key) == 0:  # single use: a parallel request spent it first
        raise bad_request("otp_expired", "That code has expired. Request a new one.")


async def find_user(session: AsyncSession, channel: str, identifier: str) -> User | None:
    column = User.phone if channel == "phone" else User.email
    return await session.scalar(select(User).where(column == identifier))


async def get_or_create_user(session: AsyncSession, channel: str, identifier: str, name: str | None) -> User:
    """The user behind a verified identifier, created on first use.

    A user created earlier without signing in (a staff invite for this phone or email) is returned as is,
    so their first sign-in just logs them in. Deleted accounts have no identifiers left, so signing up with
    the same phone or email again creates a fresh account.
    """
    user = await find_user(session, channel, identifier)
    if user is None:
        try:
            async with session.begin_nested():
                user = User(
                    phone=identifier if channel == "phone" else None,
                    email=identifier if channel == "email" else None,
                    name=name,
                    role=UserRole.attendee,
                )
                session.add(user)
        except IntegrityError:  # someone signed up with it a moment ago
            user = await find_user(session, channel, identifier)
            if user is None:
                raise
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled.")
    if name and not user.name:
        user.name = name
    return user


async def issue_tokens(redis: Redis, user_id: uuid.UUID) -> dict:
    access, expires_in = create_access_token(user_id)
    refresh, jti, ttl = create_refresh_token(user_id)
    await redis.set(f"refresh:{jti}", str(user_id), ex=ttl)
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "expires_in": expires_in}


async def rotate_refresh(redis: Redis, session: AsyncSession, refresh_token: str) -> tuple[User, dict]:
    claims = decode_token(refresh_token, "refresh")
    # GETDEL makes rotation atomic: a refresh token works exactly once.
    stored = await redis.getdel(f"refresh:{claims['jti']}")
    if stored is None:
        raise unauthorized("Your session expired. Please sign in again.")
    user = await session.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active or user.deleted_at is not None:
        raise unauthorized("Your session expired. Please sign in again.")
    return user, await issue_tokens(redis, user.id)


async def revoke_refresh(redis: Redis, refresh_token: str) -> None:
    try:
        claims = decode_token(refresh_token, "refresh")
    except AppError:
        return
    await redis.delete(f"refresh:{claims['jti']}")
