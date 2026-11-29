from redis.asyncio import Redis

from app.config import get_settings

_client: Redis | None = None


def set_redis(client: Redis | None) -> None:
    global _client
    _client = client


def _build_client() -> Redis:
    url = get_settings().redis_url
    if url.startswith("fakeredis:"):
        # One in-process store shared by every request, for running without a Redis server.
        if get_settings().environment == "production":
            raise RuntimeError("REDIS_URL=fakeredis:// is not allowed in production.")
        from fakeredis import FakeAsyncRedis

        return FakeAsyncRedis(decode_responses=True)
    return Redis.from_url(url, decode_responses=True)


def get_redis() -> Redis:
    """FastAPI dependency (overridable in tests)."""
    global _client
    if _client is None:
        _client = _build_client()
    return _client
