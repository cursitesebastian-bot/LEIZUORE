import re
from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ORIGIN = re.compile(r"^https?://[^/\s]+$")


def split_origins(value: str) -> list[str]:
    """'http://a.com, http://b.com/' -> ['http://a.com', 'http://b.com']."""
    return [part.strip().rstrip("/") for part in value.split(",") if part.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"  # development | production | test
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://zoure:zoure@localhost:5432/zoure"
    # "fakeredis://" = in-process fake Redis for local development (refused in production).
    redis_url: str = "redis://localhost:6379/0"
    # Run background jobs inside the request instead of an ARQ worker (local development).
    jobs_inline: bool = False

    # Where the Next.js app lives. Comma separated list: CORS allows every origin,
    # the first one is canonical (payment redirects go there).
    frontend_url: str = "http://localhost:3000"
    # Public URL of this API (used for payment callbacks and local uploads).
    api_public_url: str = "http://localhost:8000"

    # Secrets: no real defaults in production, see Settings.validate_production().
    jwt_secret: str = "dev-only-jwt-secret-change-me-32-bytes-min"
    qr_secret: str = "dev-only-qr-secret-change-me-32-bytes-min"
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_seconds: int = 30 * 24 * 3600

    otp_ttl_seconds: int = 300  # codes expire in 5 minutes
    otp_max_attempts: int = 5
    otp_send_limit: int = 3  # sends per identifier per window
    otp_send_window_seconds: int = 600
    otp_request_ip_limit: int = 20  # POST /auth/otp/request per IP per 10 minutes
    otp_verify_ip_limit: int = 40  # POST /auth/otp/verify per IP per 10 minutes
    # Development only: this code is accepted for any OTP (no SMS needed). Ignored unless
    # ENVIRONMENT=development and refused at startup in production.
    dev_otp_code: str | None = None

    # Platform fee in basis points (800 = 8%). Copied to each host at creation.
    default_platform_fee_bps: int = 800
    booking_hold_minutes: int = 10  # unpaid pending bookings expire after this
    refund_cutoff_hours: int = 24  # attendee refunds allowed this long before start
    default_event_duration_hours: int = 3  # a one-time listing without an end time lasts this long
    review_unverified_hosts: bool = True  # unverified hosts go through admin review before publishing
    payout_hold_hours: int = 48  # sale money is withdrawable this long after the slot ended
    min_payout_npr: int = 1000

    # Payments. "mock" adds a fake provider for local testing and is refused in production.
    payments_mode: Literal["live", "mock"] = "live"
    khalti_base_url: str = "https://dev.khalti.com/api/v2"
    khalti_secret_key: str = ""
    esewa_form_url: str = "https://rc-epay.esewa.com.np/api/epay/main/v2/form"
    esewa_status_url: str = "https://rc.esewa.com.np/api/epay/transaction/status/"
    esewa_product_code: str = "EPAYTEST"
    esewa_secret_key: str = "8gBm/:&EnhH.1/q"  # public eSewa sandbox key

    # Image storage: "s3" (S3, Cloudflare R2, MinIO) or "local" (dev only)
    storage_backend: str = "local"
    local_upload_dir: str = "./uploads"
    s3_bucket: str = ""
    s3_region: str = "auto"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_public_base_url: str = ""  # e.g. https://cdn.zoure.app

    # Messaging. "console" logs messages; swap in a real provider in services/messaging.py
    sms_backend: str = "console"
    email_backend: str = "console"

    @field_validator("frontend_url")
    @classmethod
    def _check_frontend_url(cls, value: str) -> str:
        origins = split_origins(value)
        if not origins or not all(_ORIGIN.match(origin) for origin in origins):
            raise ValueError("FRONTEND_URL must be one or more http(s) origins separated by commas, e.g. http://localhost:3000")
        return ",".join(origins)

    @field_validator("dev_otp_code", mode="before")
    @classmethod
    def _check_dev_otp_code(cls, value):
        if value is None or str(value).strip() == "":
            return None
        code = str(value).strip()
        if not re.fullmatch(r"[0-9]{6}", code):
            raise ValueError("DEV_OTP_CODE must be exactly 6 digits")
        return code

    @property
    def frontend_origins(self) -> list[str]:
        return split_origins(self.frontend_url)

    @property
    def frontend_origin(self) -> str:
        """Canonical frontend origin, used for redirects."""
        return self.frontend_origins[0]

    @property
    def dev_otp(self) -> str | None:
        """The fixed development OTP, or None when it must not be honoured."""
        return self.dev_otp_code if self.environment == "development" else None

    def validate_production(self) -> None:
        """Refuse to start with development-only settings in production."""
        if self.environment != "production":
            return
        problems = []
        weak = [
            name
            for name in ("jwt_secret", "qr_secret")
            if getattr(self, name).startswith("dev-only") or len(getattr(self, name)) < 32
        ]
        if weak:
            problems.append(f"set real secrets (32+ characters) for: {', '.join(weak)}")
        if self.dev_otp_code:
            problems.append("DEV_OTP_CODE must not be set")
        if self.payments_mode == "mock":
            problems.append("PAYMENTS_MODE=mock is for development only")
        if self.redis_url.startswith("fakeredis:"):
            problems.append("REDIS_URL=fakeredis:// is for development only")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
