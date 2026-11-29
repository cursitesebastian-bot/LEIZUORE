from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.auth import Location, OtpRequest, clean_name

# Nepal's bounding box, a little generous. A pin outside it is a mistake, not a place we serve.
NEPAL_LAT = (26.3, 30.5)
NEPAL_LNG = (80.0, 88.3)


class LocationIn(Location):
    label: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)

    @field_validator("label")
    @classmethod
    def _clean_label(cls, value: str) -> str:
        value = clean_name(value)
        if not value:
            raise ValueError("Give the place a name, like 'Jawalakhel, Lalitpur'.")
        return value

    @model_validator(mode="after")
    def _inside_nepal(self):
        if not (NEPAL_LAT[0] <= self.lat <= NEPAL_LAT[1] and NEPAL_LNG[0] <= self.lng <= NEPAL_LNG[1]):
            raise ValueError("Choose a place inside Nepal.")
        return self


class NotificationPrefsPatch(BaseModel):
    """Only the switches that are sent change."""

    model_config = ConfigDict(extra="forbid")

    booking_updates: bool | None = None
    reminders: bool | None = None
    marketing: bool | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _no_null(cls, value):
        if value is None:
            raise ValueError("Each notification setting must be on or off.")
        return value


class ProfilePatch(BaseModel):
    """PATCH /me. Fields that are not sent stay as they are; default_location: null clears the saved place."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    default_location: LocationIn | None = None
    notification_prefs: NotificationPrefsPatch | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, value):
        value = clean_name(value) if isinstance(value, str) else value
        if not value:
            raise ValueError("Please enter your name.")
        return value

    @field_validator("notification_prefs", mode="before")
    @classmethod
    def _prefs_not_null(cls, value):
        if value is None:
            raise ValueError("Send the notification settings to change, for example {\"marketing\": true}.")
        return value


class IdentifierVerify(OtpRequest):
    code: str = Field(pattern=r"^[0-9]{6}$", description="6-digit code")
