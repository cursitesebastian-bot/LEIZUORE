import pytest
from fastapi import APIRouter, Depends

from app.errors import AppError
from app.ratelimit import hit, rate_limit, rate_limit_user


async def test_hit_allows_up_to_the_limit_then_raises_429_with_retry_after(redis):
    for _ in range(3):
        await hit(redis, "rl:t", 3, 600)
    with pytest.raises(AppError) as refused:
        await hit(redis, "rl:t", 3, 600)
    error = refused.value
    assert error.status_code == 429 and error.code == "rate_limited"
    assert 0 < int(error.headers["Retry-After"]) <= 600
    assert "10 min" in error.message
    assert 0 < await redis.ttl("rl:t") <= 600


async def test_a_counter_that_lost_its_expiry_is_repaired_instead_of_blocking_forever(redis):
    await redis.set("rl:stuck", 7)  # as if the process died between INCR and EXPIRE
    with pytest.raises(AppError):
        await hit(redis, "rl:stuck", 3, 60)
    assert 0 < await redis.ttl("rl:stuck") <= 60


@pytest.fixture
def limited(app):
    router = APIRouter(prefix="/_t")
    limits = {"n": 2}

    @router.get("/by-ip", dependencies=[Depends(rate_limit("probe_ip", 2, 60))])
    async def by_ip():
        return {"ok": True}

    @router.get("/by-user", dependencies=[Depends(rate_limit_user("probe_user", 2, 60))])
    async def by_user():
        return {"ok": True}

    @router.get("/by-setting", dependencies=[Depends(rate_limit("probe_setting", lambda: limits["n"], 60))])
    async def by_setting():
        return {"ok": True}

    app.include_router(router)
    return limits


async def test_per_ip_limit_is_a_route_dependency(limited, client):
    assert [(await client.get("/_t/by-ip")).status_code for _ in range(3)] == [200, 200, 429]
    r = await client.get("/_t/by-ip")
    assert r.json()["error"]["code"] == "rate_limited" and "Retry-After" in r.headers


async def test_the_limit_may_be_a_callable_that_follows_settings(limited, client):
    assert [(await client.get("/_t/by-setting")).status_code for _ in range(3)] == [200, 200, 429]
    limited["n"] = 10  # raised at runtime: the very next call is allowed again
    assert (await client.get("/_t/by-setting")).status_code == 200


async def test_per_user_limit_counts_each_user_separately(limited, client, mk, auth):
    alice, bob = await mk.user(), await mk.user()
    assert [(await client.get("/_t/by-user", headers=auth(alice))).status_code for _ in range(3)] == [200, 200, 429]
    assert (await client.get("/_t/by-user", headers=auth(bob))).status_code == 200


async def test_per_user_limit_needs_a_signed_in_user_and_counts_nothing_otherwise(limited, client, redis):
    assert (await client.get("/_t/by-user")).status_code == 401
    assert await redis.keys("rl:probe_user:*") == []
