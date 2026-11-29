"""Fixed-window rate limiting on Redis.

    @router.post("/x", dependencies=[Depends(rate_limit("x", 20, 600))])          # per client IP
    @router.post("/y", dependencies=[Depends(rate_limit_user("y", 20, 60))])      # per signed-in user
"""

import math
from collections.abc import Callable

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.deps import get_current_user
from app.errors import AppError
from app.models import User
from app.redis import get_redis


async def hit(redis: Redis, key: str, limit: int, window: int) -> None:
    """Count one hit; raise 429 when over the limit."""
    count = await redis.incr(key)
    ttl = await redis.ttl(key)
    if ttl < 0:  # first hit, or a counter that lost its expiry (crash between INCR and EXPIRE)
        await redis.expire(key, window)
        ttl = window
    if count > limit:
        raise AppError(
            429,
            "rate_limited",
            f"Too many tries. Please wait {max(1, math.ceil(ttl / 60))} min and try again.",
            headers={"Retry-After": str(max(ttl, 1))},
        )


def client_ip(request: Request) -> str:
    # Run uvicorn with --proxy-headers behind a trusted proxy so this is the real client.
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int | Callable[[], int], window: int) -> Callable:
    """Per-IP limiter used as a route dependency. `limit` may be a callable so it can follow settings."""

    async def dependency(request: Request, redis: Redis = Depends(get_redis)) -> None:
        await hit(redis, f"rl:{name}:{client_ip(request)}", limit() if callable(limit) else limit, window)

    return dependency


def rate_limit_user(name: str, limit: int | Callable[[], int], window: int) -> Callable:
    """Per-user limiter (the caller must be signed in)."""

    async def dependency(user: User = Depends(get_current_user), redis: Redis = Depends(get_redis)) -> None:
        await hit(redis, f"rl:{name}:u:{user.id}", limit() if callable(limit) else limit, window)

    return dependency
