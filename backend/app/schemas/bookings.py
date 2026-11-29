from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models import (
    BookingStatus,
    CancelledBy,
    ListingCategory,
    PaymentProvider,
    PaymentStatus,
    RefundStatus,
    TicketStatus,
)


class BookingItemIn(BaseModel):
    ticket_type_id: uuid.UUID
    quantity: int = Field(ge=1, le=50)


class BookingCreateIn(BaseModel):
    listing_id: uuid.UUID
    slot_id: uuid.UUID
    items: list[BookingItemIn] = Field(min_length=1, max_length=20)
    party_size: int | None = Field(default=None, ge=1, le=100)


class BookingListingSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    category: ListingCategory
    cover_image_url: str | None = None
    venue_name: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    is_online: bool
    online_url: str | None = None


class BookingSlotSummary(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime


class BookingTicketOut(BaseModel):
    id: uuid.UUID
    ticket_type_id: uuid.UUID
    ticket_type_name: str
    status: TicketStatus
    admits: int
    unit_price_npr: int
    qr_token: str | None = None
    short_code: str
    checked_in_at: datetime | None = None


class BookingPaymentSummary(BaseModel):
    provider: PaymentProvider
    status: PaymentStatus


class BookingRefundSummary(BaseModel):
    status: RefundStatus
    amount_npr: int


class BookingOut(BaseModel):
    id: uuid.UUID
    status: BookingStatus
    total_npr: int
    expires_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancelled_by: CancelledBy | None = None
    party_size: int | None = None
    listing: BookingListingSummary
    slot: BookingSlotSummary
    tickets: list[BookingTicketOut]
    payment: BookingPaymentSummary | None = None
    refund: BookingRefundSummary | None = None
    can_cancel: bool
    refund_if_cancelled_npr: int
    created_at: datetime


class BookingPage(BaseModel):
    items: list[BookingOut]
    next_cursor: str | None = None


class SavedIdsOut(BaseModel):
    ids: list[uuid.UUID]


class PaymentInitiateIn(BaseModel):
    booking_id: uuid.UUID
    provider: PaymentProvider


class PaymentActionOut(BaseModel):
    type: Literal["redirect", "form_post"]
    url: str
    fields: dict[str, str] | None = None


class PaymentInitiationOut(BaseModel):
    payment_id: uuid.UUID
    provider: PaymentProvider
    amount_npr: int
    expires_at: datetime
    action: PaymentActionOut


class PaymentRefreshOut(BaseModel):
    status: PaymentStatus
    booking: BookingOut


class MockPaymentCompleteIn(BaseModel):
    outcome: Literal["success", "failure"]
