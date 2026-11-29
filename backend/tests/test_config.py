import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from redis.asyncio import Redis

from app import queue
from app import redis as app_redis
from app.config import Settings
from app.main import create_app

PRODUCTION = {
    "environment": "production",
    "jwt_secret": "j" * 40,
    "qr_secret": "q" * 40,
    "payments_mode": "live",
    "redis_url": "redis://redis:6379/0",
    "dev_otp_code": None,
}


def production(**changes) -> Settings:
    return Settings(**{**PRODUCTION, **changes})


# ------------------------------------------------------------ FRONTEND_URL
def test_frontend_url_may_list_several_origins_and_the_first_is_canonical():
    s = Settings(frontend_url=" http://localhost:3000/ , https://zoure.app ,")
    assert s.frontend_origins == ["http://localhost:3000", "https://zoure.app"]
    assert s.frontend_origin == "http://localhost:3000"
    assert Settings(frontend_url="https://zoure.app").frontend_origins == ["https://zoure.app"]


@pytest.mark.parametrize("value", ["", " , ", "localhost:3000", "http://a.com/app", "ftp://a.com", "http://a.com,b.com"])
def test_frontend_url_must_be_origins(value):
    with pytest.raises(ValidationError, match="FRONTEND_URL"):
        Settings(frontend_url=value)


async def preflight(client, origin, method="POST", path="/api/v1/auth/otp/request"):
    return await client.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )


async def test_cors_allows_every_configured_origin_and_nobody_else(override_settings):
    override_settings(frontend_url="http://localhost:3000,https://zoure.app")
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        for origin in ("http://localhost:3000", "https://zoure.app"):
            r = await preflight(client, origin)
            assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin
            assert "idempotency-key" in r.headers["access-control-allow-headers"].lower()
        r = await preflight(client, "https://evil.example")
        assert r.status_code == 400 and "access-control-allow-origin" not in r.headers
        r = await client.get("/healthz", headers={"Origin": "https://zoure.app"})
        assert r.headers["access-control-allow-origin"] == "https://zoure.app"
        assert "Retry-After" in r.headers["access-control-expose-headers"]


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
async def test_cors_allows_the_methods_the_contract_uses(override_settings, method):
    override_settings(frontend_url="http://localhost:3000")
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        r = await preflight(client, "http://localhost:3000", method)
        assert r.status_code == 200


# ------------------------------------------------------------ REDIS_URL=fakeredis://
def test_fakeredis_url_gives_one_shared_in_process_client(monkeypatch, override_settings):
    from fakeredis import FakeAsyncRedis

    override_settings(redis_url="fakeredis://", environment="development")
    monkeypatch.setattr(app_redis, "_client", None)
    client = app_redis.get_redis()
    assert isinstance(client, FakeAsyncRedis)
    assert app_redis.get_redis() is client  # every request shares the one store


def test_fakeredis_is_refused_in_production(monkeypatch, override_settings):
    override_settings(redis_url="fakeredis://", environment="production")
    monkeypatch.setattr(app_redis, "_client", None)
    with pytest.raises(RuntimeError, match="not allowed in production"):
        app_redis.get_redis()


def test_a_real_redis_url_builds_a_normal_client(monkeypatch, override_settings):
    override_settings(redis_url="redis://localhost:6379/0")
    monkeypatch.setattr(app_redis, "_client", None)
    assert isinstance(app_redis.get_redis(), Redis)


@pytest.mark.parametrize(
    "environment, jobs_inline, redis_url, inline",
    [
        ("test", False, "redis://localhost:6379/0", True),
        ("development", True, "redis://localhost:6379/0", True),
        ("development", False, "fakeredis://", True),  # no worker could share an in-process store
        ("development", False, "redis://localhost:6379/0", False),
        ("production", False, "redis://redis:6379/0", False),
    ],
)
def test_jobs_run_inline_when_tests_the_flag_or_fakeredis_say_so(override_settings, environment, jobs_inline, redis_url, inline):
    override_settings(environment=environment, jobs_inline=jobs_inline, redis_url=redis_url)
    assert queue._inline() is inline


# ------------------------------------------------------------ DEV_OTP_CODE and production safety
def test_dev_otp_code_must_be_six_digits_and_blank_means_unset():
    assert Settings(dev_otp_code=" 123456 ").dev_otp_code == "123456"
    assert Settings(dev_otp_code="").dev_otp_code is None
    assert Settings(dev_otp_code="012345").dev_otp_code == "012345"
    for bad in ("12345", "1234567", "12ab56", "١٢٣٤٥٦"):
        with pytest.raises(ValidationError, match="DEV_OTP_CODE"):
            Settings(dev_otp_code=bad)


@pytest.mark.parametrize(
    "environment, active",
    [("development", True), ("test", False), ("production", False), ("staging", False)],
)
def test_dev_otp_code_is_only_honoured_in_development(environment, active):
    assert Settings(environment=environment, dev_otp_code="123456").dev_otp == ("123456" if active else None)
    assert Settings(environment=environment, dev_otp_code=None).dev_otp is None


def test_a_sound_production_configuration_starts():
    production().validate_production()


@pytest.mark.parametrize(
    "changes, complaint",
    [
        ({"dev_otp_code": "123456"}, "DEV_OTP_CODE"),
        ({"payments_mode": "mock"}, "PAYMENTS_MODE=mock"),
        ({"redis_url": "fakeredis://"}, "fakeredis"),
        ({"jwt_secret": "dev-only-jwt-secret-change-me-32-bytes-min"}, "jwt_secret"),
        ({"qr_secret": "too-short"}, "qr_secret"),
    ],
)
def test_production_refuses_to_start_with_development_settings(changes, complaint):
    with pytest.raises(RuntimeError, match=complaint):
        production(**changes).validate_production()


def test_production_reports_every_problem_at_once():
    with pytest.raises(RuntimeError) as error:
        production(dev_otp_code="123456", payments_mode="mock", jwt_secret="x").validate_production()
    for fragment in ("DEV_OTP_CODE", "PAYMENTS_MODE", "jwt_secret"):
        assert fragment in str(error.value)


@pytest.mark.parametrize("environment", ["development", "test", "staging"])
def test_other_environments_are_never_refused(environment):
    Settings(environment=environment, dev_otp_code="123456", payments_mode="mock", redis_url="fakeredis://").validate_production()


def test_payments_mode_is_live_or_mock():
    assert Settings(payments_mode="mock").payments_mode == "mock"
    with pytest.raises(ValidationError):
        Settings(payments_mode="sandbox")


async def test_the_app_refuses_to_start_in_production_with_a_dev_otp_code(override_settings):
    override_settings(environment="production", dev_otp_code="123456", jwt_secret="j" * 40, qr_secret="q" * 40)
    app = create_app()
    with pytest.raises(RuntimeError, match="DEV_OTP_CODE"):
        async with app.router.lifespan_context(app):
            pass


# ------------------------------------------------------------ app wiring
async def test_auth_account_and_upload_routers_are_registered(client):
    paths = (await client.get("/openapi.json")).json()["paths"]
    for path in (
        "/api/v1/auth/otp/request",
        "/api/v1/auth/otp/verify",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/me",
        "/api/v1/me/identifiers/request",
        "/api/v1/me/identifiers/verify",
        "/api/v1/uploads/image",
    ):
        assert path in paths
    assert (await client.get("/healthz")).json() == {"status": "ok"}
