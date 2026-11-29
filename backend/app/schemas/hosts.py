from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import (
    BookingStatus,
    HostRole,
    HostType,
    ListingCategory,
    ListingKind,
    ListingStatus,
    PayoutMethod,
    PayoutRequestStatus,
    TicketKind,
    TicketStatus,
    VerificationStatus,
)
from app.schemas.listings import HostCard


class HostCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    type: HostType
    bio: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=20)
    social_links: dict[str, Any] = Field(default_factory=dict)
    address: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter a host name (at least 2 characters).")
        return v


class HostPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    type: HostType | None = None
    bio: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=20)
    social_links: dict[str, Any] | None = None
    address: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    logo_url: str | None = Field(default=None, max_length=500)


class HostVerificationIn(BaseModel):
    doc_type: Literal["pan", "vat", "national_id", "citizenship"]
    doc_number: str = Field(min_length=3, max_length=40)
    document_key: str = Field(min_length=5, max_length=200)


class HostPrivateOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    type: HostType
    logo_url: str | None = None
    bio: str | None = None
    phone: str | None = None
    social_links: dict[str, Any] = Field(default_factory=dict)
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    verification_status: VerificationStatus
    verification_note: str | None = None
    platform_fee_bps: int
    role: HostRole
    can_sell_paid: bool
    review_required: bool


class DashboardNextListing(BaseModel):
    id: uuid.UUID
    title: str
    starts_at: datetime


class HostDashboardOut(BaseModel):
    upcoming_listings: int
    live_listings: int
    in_review: int
    tickets_sold: int
    gross_npr: int
    fee_npr: int
    net_npr: int
    today_bookings: int
    checked_in_today: int
    next_listing: DashboardNextListing | None = None


class ListingCan(BaseModel):
    edit: bool
    publish: bool
    pause: bool
    resume: bool
    duplicate: bool
    cancel: bool
    delete: bool


class HostListingRowOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    category: ListingCategory
    subtype: str | None = None
    kind: ListingKind
    status: ListingStatus
    rejection_reason: str | None = None
    cover_image_url: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    next_slot_at: datetime | None = None
    tickets_sold: int
    capacity_total: int
    revenue_npr: int
    created_at: datetime
    updated_at: datetime
    can: ListingCan


class HostListingPage(BaseModel):
    items: list[HostListingRowOut]
    next_cursor: str | None = None


class HostTicketTypeIn(BaseModel):
    id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    price_npr: int = Field(ge=0, le=1_000_000)
    capacity: int = Field(ge=1, le=100_000)
    max_per_user: int = Field(default=10, ge=1, le=100)
    admits: int = Field(default=1, ge=1, le=100)
    kind: TicketKind = TicketKind.standard
    party_min: int | None = Field(default=None, ge=1, le=100)
    party_max: int | None = Field(default=None, ge=1, le=100)
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    position: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _party_order(self):
        if self.party_min is not None and self.party_max is not None and self.party_max < self.party_min:
            raise ValueError("party_max must be at least party_min.")
        return self


class HostTicketTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    price_npr: int
    capacity: int
    max_per_user: int
    admits: int
    kind: TicketKind
    party_min: int | None = None
    party_max: int | None = None
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    position: int
    is_active: bool


class HostListingCreateIn(BaseModel):
    category: ListingCategory
    subtype: str | None = Field(default=None, max_length=40)
    kind: ListingKind | None = None
    title: str = Field(default="", max_length=160)


class HostListingPatchIn(BaseModel):
    category: ListingCategory | None = None
    subtype: str | None = Field(default=None, max_length=40)
    kind: ListingKind | None = None
    title: str | None = Field(default=None, max_length=160)
    description: str | None = None
    cover_image_url: str | None = Field(default=None, max_length=500)
    gallery: list[str] | None = Field(default=None, max_length=5)
    venue_name: str | None = Field(default=None, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    area: str | None = Field(default=None, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    is_online: bool | None = None
    online_url: str | None = Field(default=None, max_length=500)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    registration_deadline: datetime | None = None
    schedule: dict[str, Any] | None = None
    attributes: dict[str, Any] | None = None
    whats_included: list[str] | None = None
    rules: str | None = None
    age_min: int | None = Field(default=None, ge=0, le=99)
    ticket_types: list[HostTicketTypeIn] | None = None


class HostSlotPreview(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    status: str


class HostListingOut(HostListingRowOut):
    description: str | None = None
    gallery: list[str] = Field(default_factory=list)
    venue_name: str | None = None
    address: str | None = None
    area: str | None = None
    lat: float | None = None
    lng: float | None = None
    is_online: bool
    online_url: str | None = None
    registration_deadline: datetime | None = None
    schedule: dict[str, Any] | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    whats_included: list[str] = Field(default_factory=list)
    rules: str | None = None
    age_min: int | None = None
    ticket_types: list[HostTicketTypeOut] = Field(default_factory=list)
    slots_preview: list[HostSlotPreview] = Field(default_factory=list)


class PublishOut(BaseModel):
    status: ListingStatus
    listing: HostListingOut


class CancelListingIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class TeamMemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    role: HostRole
    created_at: datetime


class TeamAddIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = None
    email: str | None = None

    @model_validator(mode="after")
    def _one_contact(self):
        if not self.phone and not self.email:
            raise ValueError("Enter a phone number or email address.")
        return self


class PayoutBalanceOut(BaseModel):
    available_npr: int
    in_hold_npr: int
    requested_npr: int
    paid_npr: int
    min_payout_npr: int
    hold_hours: int


class PayoutRequestOut(BaseModel):
    id: uuid.UUID
    amount_npr: int
    status: PayoutRequestStatus
    method: PayoutMethod
    note: str | None = None
    requested_at: datetime
    processed_at: datetime | None = None


class HostPayoutsOut(BaseModel):
    balance: PayoutBalanceOut
    items: list[PayoutRequestOut]


class PayoutCreateIn(BaseModel):
    amount_npr: int = Field(ge=1)
    method: PayoutMethod
    account: dict[str, Any]


class HostBookingRow(BaseModel):
    booking_id: uuid.UUID
    attendee_name: str | None = None
    attendee_phone: str | None = None
    attendee_email: str | None = None
    ticket_summary: str
    tickets: int
    status: BookingStatus
    total_npr: int
    slot_starts_at: datetime
    checked_in: int
    created_at: datetime


class HostBookingsTotals(BaseModel):
    bookings: int
    tickets: int
    revenue_npr: int


class HostBookingsOut(BaseModel):
    items: list[HostBookingRow]
    next_cursor: str | None = None
    totals: HostBookingsTotals


class AnnounceIn(BaseModel):
    message: str = Field(min_length=5, max_length=1000)
    channel: Literal["sms", "email", "both"] = "both"
    slot_id: uuid.UUID | None = None


class AnnounceOut(BaseModel):
    recipients: int


class CheckinListingSummary(BaseModel):
    id: uuid.UUID
    title: str
    category: ListingCategory


class ScanListingChoicePage(BaseModel):
    items: list[CheckinListingSummary]
    next_cursor: str | None = None


class CheckinCounters(BaseModel):
    checked_in: int
    total: int


class CheckinAttendeeRow(BaseModel):
    ticket_id: uuid.UUID
    booking_id: uuid.UUID
    name: str | None = None
    phone: str | None = None
    ticket_type: str
    admits: int
    status: TicketStatus
    checked_in_at: datetime | None = None


class CheckinOut(BaseModel):
    listing: CheckinListingSummary
    slots: list[HostSlotPreview]
    slot_id: uuid.UUID | None = None
    counters: CheckinCounters
    attendees: list[CheckinAttendeeRow]
    recent: list[CheckinAttendeeRow]


class ScanIn(BaseModel):
    listing_id: uuid.UUID
    token: str = Field(min_length=1, max_length=200)


class ScanResultOut(BaseModel):
    result: Literal["valid", "already_used", "wrong_event", "cancelled", "not_found", "not_today"]
    message: str
    attendee_name: str | None = None
    ticket_type: str | None = None
    admits: int | None = None
    checked_in_at: datetime | None = None
    counters: CheckinCounters


class AdminListingRowOut(HostListingRowOut):
    host: HostCard
