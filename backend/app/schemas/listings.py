from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models import HostType, ListingCategory, ListingKind, TicketKind


class AreaOut(BaseModel):
    label: str
    area: str
    district: str
    lat: float
    lng: float


class HostCard(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    type: HostType
    logo_url: str | None = None
    bio: str | None = None
    is_verified: bool


class HostPublicDetail(HostCard):
    social_links: dict[str, Any] = Field(default_factory=dict)
    phone: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None


class ScheduleSummary(BaseModel):
    label: str
    open_now: bool
    hours_today: str | None = None


class ListingCard(BaseModel):
    id: uuid.UUID
    slug: str
    category: ListingCategory
    subtype: str | None = None
    kind: ListingKind
    title: str
    cover_image_url: str | None = None
    venue_name: str | None = None
    area: str | None = None
    is_online: bool
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    schedule_summary: ScheduleSummary | None = None
    next_slot_at: datetime | None = None
    price_from_npr: int | None = None
    is_free: bool
    distance_km: float | None = None
    going: int
    size_label: Literal["Intimate", "Medium", "Large", "Huge"] | None = None
    popularity_label: str | None = None
    availability: Literal["available", "few_left", "sold_out"] | None = None
    highlights: dict[str, Any] = Field(default_factory=dict)
    host: HostCard
    rating: float | None = None
    week_slots: list[datetime] | None = None


class ListingImageOut(BaseModel):
    url: str
    position: int


class TicketTypePublic(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    price_npr: int
    admits: int
    kind: TicketKind
    max_per_user: int
    party_min: int | None = None
    party_max: int | None = None
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    sale_status: Literal["on_sale", "not_started", "ended"]


class CancellationPolicy(BaseModel):
    refund_window_hours: int
    text: str


class ListingDetail(ListingCard):
    description: str | None = None
    images: list[ListingImageOut] = Field(default_factory=list)
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    whats_included: list[str] = Field(default_factory=list)
    rules: str | None = None
    age_min: int | None = None
    schedule: dict[str, Any] | None = None
    registration_deadline: datetime | None = None
    ticket_types: list[TicketTypePublic] = Field(default_factory=list)
    booking_status: Literal["open", "sold_out", "closed", "ended"]
    primary_slot_id: uuid.UUID | None = None
    cancellation_policy: CancellationPolicy
    host: HostPublicDetail


class ListScope(BaseModel):
    mode: Literal["nearby", "all"]
    lat: float | None = None
    lng: float | None = None
    radius_km: float | None = None
    total: int


class ListingPage(BaseModel):
    items: list[ListingCard]
    next_cursor: str | None = None
    scope: ListScope


class SlotTicketOut(BaseModel):
    ticket_type_id: uuid.UUID
    remaining: int
    on_sale: bool


class SlotOut(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    status: Literal["open", "closed", "sold_out", "past"]
    tickets: list[SlotTicketOut]


class ListingSlotsOut(BaseModel):
    slots: list[SlotOut]
    timezone: str = "Asia/Kathmandu"


class PublicHostListings(BaseModel):
    upcoming: list[ListingCard]
    always_on: list[ListingCard]


class PublicHostOut(BaseModel):
    host: HostPublicDetail
    listings: PublicHostListings


class ReportIn(BaseModel):
    reason: str = Field(min_length=2, max_length=60)
    details: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Please pick a reason.")
        return v

    @field_validator("details")
    @classmethod
    def _clean_details(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else None
