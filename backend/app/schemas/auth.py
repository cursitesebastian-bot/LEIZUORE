import uuid
from typing import Literal

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.models import HostRole, UserRole, VerificationStatus
from app.utils import normalize_phone

def clean_name(value: str | None) -> str | None:
    """Trim and collapse whitespace; blank becomes None."""
    if value is None:
        return None
    return " ".join(value.split()) or None


class OtpRequest(BaseModel):
    channel: Literal["phone", "email"]
    identifier: str = Field(max_length=254, description="Nepali mobile (98XXXXXXXX) or email")

    @field_validator("identifier")
    @classmethod
    def normalize(cls, value: str, info: ValidationInfo) -> str:
        channel = info.data.get("channel")
        try:
            if channel == "phone":
                return normalize_phone(value)
            if channel == "email":
                return validate_email(value, check_deliverability=False).normalized.lower()
        except (ValueError, EmailNotValidError):
            raise ValueError(
                "Enter a Nepali mobile number like 98XXXXXXXX" if channel == "phone" else "Enter a valid email address"
            ) from None
        return value  # the channel itself was invalid; that error is reported instead


class OtpVerify(OtpRequest):
    code: str = Field(pattern=r"^[0-9]{6}$", description="6-digit code")
    name: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return clean_name(value)


class OtpSent(BaseModel):
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


class Location(BaseModel):
    label: str
    lat: float
    lng: float


class NotificationPrefs(BaseModel):
    booking_updates: bool = True
    reminders: bool = True
    marketing: bool = False


class MembershipOut(BaseModel):
    host_id: uuid.UUID
    host_name: str
    host_slug: str
    role: HostRole
    verification_status: VerificationStatus
    logo_url: str | None


class Me(BaseModel):
    id: uuid.UUID
    phone: str | None
    email: str | None
    name: str | None
    role: UserRole
    default_location: Location | None
    notification_prefs: NotificationPrefs
    memberships: list[MembershipOut]


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class AuthResponse(TokenPair):
    user: Me
