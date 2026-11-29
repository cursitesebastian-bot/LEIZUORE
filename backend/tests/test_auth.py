import asyncio

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import HostRole, User
from app.services.messaging import console
from app.utils import normalize_phone

PHONE = "9841234567"
E164 = "+9779841234567"
OTHER_PHONE = "9851234567"


async def verify(client, code, identifier=PHONE, channel="phone", **extra):
    return await client.post(
        "/api/v1/auth/otp/verify", json={"channel": channel, "identifier": identifier, "code": code, **extra}
    )


def wrong_code(real: str) -> str:
    return "111111" if real == "000000" else "000000"


# ------------------------------------------------------------ phone numbers
@pytest.mark.parametrize(
    "raw", ["9841234567", "+977 984-1234567", "009779841234567", "09841234567", "९८४१२३४५६७", "+९७७ ९८४१२३४५६७"]
)
def test_phone_normalization(raw):
    assert normalize_phone(raw) == E164


@pytest.mark.parametrize("raw", ["12345", "9541234567", "+14155550123", "984123456", ""])
def test_phone_rejects_non_nepali_mobile(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)


async def test_invalid_phone_gives_plain_message(client, auth):
    r = await auth.request_code(client, "12345")
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "Enter a Nepali mobile number like 98XXXXXXXX"
    assert error["details"] == [{"field": "identifier", "message": "Enter a Nepali mobile number like 98XXXXXXXX"}]


async def test_invalid_email_gives_plain_message(client, auth):
    r = await auth.request_code(client, "not-an-email", "email")
    assert r.status_code == 422
    assert r.json()["error"]["message"] == "Enter a valid email address"


async def test_code_must_be_six_ascii_digits(client, auth):
    await auth.request_code(client)
    for code in ("12345", "1234567", "abcdef", "١٢٣٤٥٦"):  # the last one is Arabic-Indic digits
        r = await verify(client, code)
        assert r.status_code == 422, code


# ------------------------------------------------------------ sign in
async def test_phone_login_creates_user_and_tokens(client, auth):
    data = await auth.login(client, name="  Sita   Rai ")
    assert data["token_type"] == "bearer" and data["expires_in"] == 15 * 60
    user = data["user"]
    assert user["phone"] == E164 and user["email"] is None
    assert user["name"] == "Sita Rai"
    assert user["role"] == "attendee"
    assert user["memberships"] == []
    me = await client.get("/api/v1/auth/me", headers=auth.bearer(data["access_token"]))
    assert me.status_code == 200 and me.json() == user


async def test_email_login_lowercases_the_address(client, auth):
    data = await auth.login(client, "Host@Example.com", "email")
    assert data["user"]["email"] == "host@example.com"
    assert console.outbox[-1].channel == "email"
    assert console.outbox[-1].to == "host@example.com"


async def test_logging_in_again_returns_the_same_account(client, auth, db):
    first = await auth.login(client, name="Sita")
    second = await auth.login(client, name="Someone else")
    assert first["user"]["id"] == second["user"]["id"]
    assert second["user"]["name"] == "Sita"  # a name given later never overwrites the existing one
    assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_otp_is_six_digits_and_only_its_hash_is_stored(client, redis, auth):
    r = await auth.request_code(client)
    assert r.status_code == 200 and r.json() == {"expires_in": 300}
    code = auth.last_code()
    stored = await redis.hgetall(f"otp:{E164}")
    assert len(code) == 6 and code.isdigit()
    assert code not in stored["hash"] and stored["attempts"] == "0"


async def test_new_code_replaces_the_old_one(client, auth):
    await auth.request_code(client)
    first = auth.last_code()
    await auth.request_code(client)
    second = auth.last_code()
    if first == second:
        pytest.skip("both random codes happened to be equal")
    assert (await verify(client, first)).json()["error"]["code"] == "otp_invalid"
    assert (await verify(client, second)).status_code == 200


# ------------------------------------------------------------ attempts, expiry, single use
async def test_wrong_code_counts_attempts_then_locks(client, auth):
    await auth.request_code(client)
    real = auth.last_code()
    for left in range(4, 0, -1):
        r = await verify(client, wrong_code(real))
        assert r.status_code == 400 and r.json()["error"]["code"] == "otp_invalid"
        assert f"{left} {'try' if left == 1 else 'tries'} left" in r.json()["error"]["message"]
    r = await verify(client, wrong_code(real))  # the 5th wrong try
    assert r.status_code == 429 and r.json()["error"]["code"] == "otp_locked"
    # The right code no longer works: the user must ask for a new one.
    r = await verify(client, real)
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


async def test_the_fifth_attempt_may_still_be_right(client, auth):
    await auth.request_code(client)
    real = auth.last_code()
    for _ in range(4):
        await verify(client, wrong_code(real))
    assert (await verify(client, real)).status_code == 200


async def test_code_expires_after_five_minutes(client, redis, auth):
    await auth.request_code(client)
    ttl = await redis.ttl(f"otp:{E164}")
    assert 0 < ttl <= get_settings().otp_ttl_seconds == 300
    real = auth.last_code()
    await redis.delete(f"otp:{E164}")  # what Redis does when the 5 minutes are up
    r = await verify(client, real)
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


async def test_verifying_without_asking_for_a_code_says_expired_and_leaves_nothing_behind(client, redis):
    r = await verify(client, "123456")
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"
    assert await redis.keys("otp:*") == []


async def test_code_is_single_use(client, auth):
    await auth.request_code(client)
    code = auth.last_code()
    assert (await verify(client, code)).status_code == 200
    assert (await verify(client, code)).status_code == 400


@pytest.mark.concurrent
async def test_one_code_cannot_be_spent_twice_in_parallel(client, auth):
    await auth.request_code(client)
    code = auth.last_code()
    results = await asyncio.gather(verify(client, code), verify(client, code))
    assert sorted(r.status_code for r in results) == [200, 400]


# ------------------------------------------------------------ rate limits
async def test_send_rate_limit_per_phone(client, auth):
    limit = get_settings().otp_send_limit
    for _ in range(limit):
        assert (await auth.request_code(client)).status_code == 200
    r = await auth.request_code(client)
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["Retry-After"]) > 0
    assert len(console.outbox) == limit  # nothing was sent for the refused request
    # Another number is not affected.
    assert (await auth.request_code(client, OTHER_PHONE)).status_code == 200


async def test_send_limit_is_shared_by_phone_and_email_spellings_of_the_same_identifier(client, auth):
    for _ in range(get_settings().otp_send_limit):
        await auth.request_code(client, "9841234567")
    r = await auth.request_code(client, "+977 984-1234567")  # same number, different spelling
    assert r.status_code == 429


async def test_request_limit_per_ip(client, auth, override_settings):
    override_settings(otp_request_ip_limit=2)
    assert (await auth.request_code(client, "9841111111")).status_code == 200
    assert (await auth.request_code(client, "9842222222")).status_code == 200
    r = await auth.request_code(client, "9843333333")  # a new number, but the same client address
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


async def test_verify_limit_per_ip(client, override_settings):
    override_settings(otp_verify_ip_limit=2)
    for _ in range(2):
        assert (await verify(client, "123456")).status_code == 400
    r = await verify(client, "123456")
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


# ------------------------------------------------------------ DEV_OTP_CODE
async def test_dev_code_signs_anyone_in_during_development(client, override_settings):
    override_settings(environment="development", dev_otp_code="123456")
    r = await verify(client, "123456", identifier="9861234567")  # no code was ever requested
    assert r.status_code == 200 and r.json()["user"]["phone"] == "+9779861234567"
    r = await verify(client, "123456", identifier="host@example.com", channel="email")
    assert r.status_code == 200


async def test_dev_code_works_next_to_a_real_pending_code_and_clears_it(client, auth, redis, override_settings):
    override_settings(environment="development", dev_otp_code="123456")
    await auth.request_code(client)
    assert (await verify(client, "123456")).status_code == 200
    assert await redis.keys("otp:*") == []


async def test_other_wrong_codes_are_still_rejected_in_development(client, override_settings):
    override_settings(environment="development", dev_otp_code="123456")
    r = await verify(client, "654321")
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


@pytest.mark.parametrize("environment", ["test", "production", "staging"])
async def test_dev_code_is_ignored_outside_development(client, override_settings, environment):
    override_settings(environment=environment, dev_otp_code="123456")
    r = await verify(client, "123456")
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


# ------------------------------------------------------------ accounts that already exist
async def test_staff_invite_logs_in_without_creating_a_duplicate(client, auth, db, mk):
    host = await mk.host(await mk.user())
    invited = await mk.user(phone=E164, name=None)  # what inviting a phone number to scan tickets leaves behind
    await mk.member(host, invited, HostRole.staff)

    data = await auth.login(client, name="Ram")
    assert data["user"]["id"] == str(invited.id)
    assert data["user"]["name"] == "Ram"  # the invite had no name yet
    assert [(m["host_id"], m["role"]) for m in data["user"]["memberships"]] == [(str(host.id), "staff")]
    assert await db.scalar(select(func.count()).select_from(User).where(User.phone == E164)) == 1


async def test_staff_invite_by_email_logs_in_too(client, auth, mk):
    invited = await mk.user(email="scanner@example.com", name=None)
    data = await auth.login(client, "Scanner@Example.com", "email")
    assert data["user"]["id"] == str(invited.id)


async def test_disabled_account_cannot_sign_in(client, auth, mk):
    await mk.user(phone=E164, is_active=False)
    await auth.request_code(client)
    r = await verify(client, auth.last_code())
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


@pytest.mark.concurrent
async def test_two_sign_ups_at_once_create_one_account(client, db, override_settings):
    override_settings(environment="development", dev_otp_code="123456")
    results = await asyncio.gather(*(verify(client, "123456") for _ in range(3)))
    assert [r.status_code for r in results] == [200, 200, 200]
    assert len({r.json()["user"]["id"] for r in results}) == 1
    assert await db.scalar(select(func.count()).select_from(User)) == 1


# ------------------------------------------------------------ tokens
async def test_refresh_rotates_and_cannot_be_reused(client, auth):
    data = await auth.login(client)
    r1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r1.status_code == 200
    new = r1.json()
    assert new["refresh_token"] != data["refresh_token"] and new["user"] == data["user"]
    r2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r2.status_code == 401
    # The newly issued refresh token works (once).
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": new["refresh_token"]})).status_code == 200


async def test_access_and_refresh_tokens_are_not_interchangeable(client, auth):
    data = await auth.login(client)
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": data["access_token"]})).status_code == 401
    r = await client.get("/api/v1/auth/me", headers=auth.bearer(data["refresh_token"]))
    assert r.status_code == 401


async def test_logout_revokes_the_refresh_token(client, auth):
    data = await auth.login(client)
    assert (await client.post("/api/v1/auth/logout", json={"refresh_token": data["refresh_token"]})).status_code == 204
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 401
    # Logging out twice, or with garbage, is harmless.
    assert (await client.post("/api/v1/auth/logout", json={"refresh_token": "nope"})).status_code == 204


async def test_missing_and_garbage_tokens(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"
    assert r.json()["error"]["code"] == "unauthorized"
    r = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


async def test_expired_access_token_is_a_401_so_the_client_refreshes(client, override_settings, mk, auth):
    override_settings(access_token_ttl_seconds=-5)
    user = await mk.user()
    r = await client.get("/api/v1/auth/me", headers=auth(user))
    assert r.status_code == 401
    assert "expired" in r.json()["error"]["message"]


async def test_disabled_user_with_a_valid_token_gets_403(client, mk, auth):
    user = await mk.user(is_active=False)
    r = await client.get("/api/v1/auth/me", headers=auth(user))
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


async def test_refresh_fails_for_a_disabled_user(client, auth, db):
    data = await auth.login(client)
    user = await db.scalar(select(User))
    user.is_active = False
    await db.commit()
    r = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 401
