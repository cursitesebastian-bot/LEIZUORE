"""SQLAlchemy 2.0 models. The data model is section B of docs/api-contract.md.

Conventions
- UUID primary keys generated in Python.
- All timestamps are timezone-aware and stored in UTC (UTCDateTime also keeps
  SQLite, used in fast tests, honest about tz).
- Money is whole NPR rupees (int). Khalti/eSewa amounts are derived from it.
- Enums are stored as plain strings with a CHECK constraint (no native PG
  enums), which keeps migrations simple.
- Every constraint and index has a deterministic name (NAMING_CONVENTION), so
  migrations can drop them by name. A CheckConstraint must therefore always get a
  short name: CheckConstraint("price_npr >= 0", name="price_nonneg") -> ck_<table>_price_nonneg.
- Partial indexes need both postgresql_where and sqlite_where (see _partial()).
- Relationships are lazy="raise_on_sql": touching a relationship that was not loaded
  raises instead of doing hidden async I/O. Load what you need with
  selectinload()/joinedload() at the call site.
- JSON columns do not notice in-place edits: assign a new dict/list to change them.
- slot_inventory.sold is only ever changed by a conditional UPDATE (contract section F).
"""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.config import get_settings
from app.utils import RESERVED_HOST_SLUGS

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class UTCDateTime(TypeDecorator):
    """Timezone-aware datetimes in, UTC-aware datetimes out (also on SQLite)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime not allowed; use timezone-aware values")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# none_as_null: Python None is stored as SQL NULL, not as the JSON value null.
JSONType = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")

LAZY = "raise_on_sql"


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    """String column with a CHECK constraint named ck_<table>_<name>."""
    return Enum(
        cls,
        name=name,
        native_enum=False,
        length=24,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )


def _partial(condition: str) -> dict:
    """Keyword arguments that make an Index partial on PostgreSQL and SQLite."""
    return {"postgresql_where": text(condition), "sqlite_where": text(condition)}


def utcnow() -> datetime:
    return datetime.now(UTC)


def default_notification_prefs() -> dict:
    return {"booking_updates": True, "reminders": True, "marketing": False}


def _default_fee_bps() -> int:
    return get_settings().default_platform_fee_bps


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# ----------------------------------------------------------------- enums
class UserRole(enum.StrEnum):
    """Site-wide role. Hosting is a membership (HostMember), not a role."""

    attendee = "attendee"
    admin = "admin"


class HostType(enum.StrEnum):
    organizer = "organizer"
    venue = "venue"
    restaurant = "restaurant"
    gym_studio = "gym_studio"
    individual = "individual"


class VerificationStatus(enum.StrEnum):
    none = "none"
    pending = "pending"
    verified = "verified"
    rejected = "rejected"


class HostRole(enum.StrEnum):
    owner = "owner"  # everything
    staff = "staff"  # scan tickets only (routes must opt in, see app/deps.py)


class ListingCategory(enum.StrEnum):
    events = "events"
    activities = "activities"
    fitness = "fitness"
    shows = "shows"
    bites = "bites"


class ListingKind(enum.StrEnum):
    one_time = "one_time"
    always_on = "always_on"


class ListingStatus(enum.StrEnum):
    draft = "draft"
    in_review = "in_review"
    published = "published"
    paused = "paused"
    ended = "ended"
    cancelled = "cancelled"
    rejected = "rejected"
    deleted = "deleted"  # soft delete; money records stay


class SlotStatus(enum.StrEnum):
    open = "open"
    closed = "closed"


class TicketKind(enum.StrEnum):
    standard = "standard"
    vip = "vip"
    group = "group"
    table = "table"
    drop_in = "drop_in"
    pack = "pack"


class BookingStatus(enum.StrEnum):
    pending = "pending"  # seats held, waiting for payment
    confirmed = "confirmed"  # paid, or free
    cancelled = "cancelled"
    expired = "expired"  # hold ran out


class CancelledBy(enum.StrEnum):
    user = "user"
    host = "host"
    admin = "admin"
    system = "system"


class TicketStatus(enum.StrEnum):
    pending = "pending"
    valid = "valid"
    checked_in = "checked_in"
    cancelled = "cancelled"


class PaymentProvider(enum.StrEnum):
    khalti = "khalti"
    esewa = "esewa"
    mock = "mock"


class PaymentStatus(enum.StrEnum):
    initiated = "initiated"
    completed = "completed"
    failed = "failed"
    refunded = "refunded"


class RefundStatus(enum.StrEnum):
    pending = "pending"
    processed = "processed"
    failed = "failed"


class RefundReason(enum.StrEnum):
    attendee_cancelled = "attendee_cancelled"
    listing_cancelled = "listing_cancelled"
    host_cancelled = "host_cancelled"
    admin = "admin"
    late_payment = "late_payment"


class PayoutRequestStatus(enum.StrEnum):
    requested = "requested"
    approved = "approved"
    rejected = "rejected"
    paid = "paid"


class PayoutMethod(enum.StrEnum):
    bank = "bank"
    khalti = "khalti"
    esewa = "esewa"


class ReportStatus(enum.StrEnum):
    open = "open"
    resolved = "resolved"
    dismissed = "dismissed"


# ----------------------------------------------------------------- accounts
class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)  # E.164
    email: Mapped[str | None] = mapped_column(String(254), unique=True)  # lowercase
    name: Mapped[str | None] = mapped_column(String(120))
    role: Mapped[UserRole] = mapped_column(_enum(UserRole, "role"), default=UserRole.attendee)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    default_location: Mapped[dict | None] = mapped_column(JSONType)  # {label, lat, lng}
    notification_prefs: Mapped[dict] = mapped_column(JSONType, default=default_notification_prefs)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Set when the account is deleted: name, phone and email are cleared (anonymised); rows that
    # reference the user (bookings, tickets, payments, audit log) stay.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    memberships: Mapped[list["HostMember"]] = relationship(
        back_populates="user", foreign_keys="HostMember.user_id", lazy=LAZY
    )

    __table_args__ = (
        CheckConstraint("deleted_at IS NOT NULL OR phone IS NOT NULL OR email IS NOT NULL", name="has_contact"),
        CheckConstraint("email IS NULL OR email = lower(email)", name="email_lowercase"),
    )


class Host(Base):
    """Anyone who lists things: a club, venue, restaurant, studio or an individual."""

    __tablename__ = "hosts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    type: Mapped[HostType] = mapped_column(_enum(HostType, "type"))
    slug: Mapped[str] = mapped_column(String(140), unique=True)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    bio: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(20))
    social_links: Mapped[dict] = mapped_column(JSONType, default=dict)
    address: Mapped[str | None] = mapped_column(String(300))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        _enum(VerificationStatus, "verification_status"), default=VerificationStatus.none
    )
    verification_doc_type: Mapped[str | None] = mapped_column(String(20))  # pan | vat | national_id | citizenship
    verification_doc_number: Mapped[str | None] = mapped_column(String(40))
    # Storage key of the private document image. Never exposed publicly.
    verification_document_key: Mapped[str | None] = mapped_column(String(200))
    verification_note: Mapped[str | None] = mapped_column(String(500))  # admin reason
    verification_submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # admin queue order
    platform_fee_bps: Mapped[int] = mapped_column(Integer, default=_default_fee_bps)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    members: Mapped[list["HostMember"]] = relationship(back_populates="host", lazy=LAZY)
    listings: Mapped[list["Listing"]] = relationship(back_populates="host", lazy=LAZY)

    __table_args__ = (
        CheckConstraint("platform_fee_bps BETWEEN 0 AND 5000", name="fee_range"),
        CheckConstraint(
            "slug NOT IN (" + ", ".join(f"'{s}'" for s in sorted(RESERVED_HOST_SLUGS)) + ")", name="slug_not_reserved"
        ),
        CheckConstraint("lat IS NULL OR lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lng IS NULL OR lng BETWEEN -180 AND 180", name="lng_range"),
    )


class HostMember(Base):
    """A user's membership of a host. owner = everything, staff = scan only."""

    __tablename__ = "host_members"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[HostRole] = mapped_column(_enum(HostRole, "role"))
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    host: Mapped[Host] = relationship(back_populates="members", lazy=LAZY)
    user: Mapped[User] = relationship(back_populates="memberships", foreign_keys=[user_id], lazy=LAZY)

    __table_args__ = (UniqueConstraint("host_id", "user_id", name="uq_host_members_host_user"),)


# ----------------------------------------------------------------- listings
class FeaturedPlacement(Base):
    """A development-only simulated placement; never represents a real payment."""

    __tablename__ = "featured_placements"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), unique=True)
    purchased_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    amount_npr: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Listing(Base):
    """Something a host offers: an event, activity, class, show or restaurant.

    one_time listings have starts_at/ends_at and exactly one slot; always_on listings have a
    weekly `schedule` and slots generated for the coming days.
    """

    __tablename__ = "listings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id"))
    title: Mapped[str] = mapped_column(String(160), default="")  # drafts may not have one yet
    slug: Mapped[str] = mapped_column(String(180), unique=True)  # stable: never changes after creation
    category: Mapped[ListingCategory] = mapped_column(_enum(ListingCategory, "category"))
    subtype: Mapped[str | None] = mapped_column(String(40))
    kind: Mapped[ListingKind] = mapped_column(_enum(ListingKind, "kind"), default=ListingKind.one_time)
    status: Mapped[ListingStatus] = mapped_column(_enum(ListingStatus, "status"), default=ListingStatus.draft)
    description: Mapped[str | None] = mapped_column(Text)
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    venue_name: Mapped[str | None] = mapped_column(String(160))
    address: Mapped[str | None] = mapped_column(String(300))
    area: Mapped[str | None] = mapped_column(String(120))
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    is_online: Mapped[bool] = mapped_column(Boolean, default=False)
    online_url: Mapped[str | None] = mapped_column(String(500))  # private: only shown to confirmed attendees
    starts_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # one_time
    ends_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # one_time
    registration_deadline: Mapped[datetime | None] = mapped_column(UTCDateTime)
    schedule: Mapped[dict | None] = mapped_column(JSONType)  # always_on: hours, slot_minutes, advance_days, blackout_dates
    attributes: Mapped[dict] = mapped_column(JSONType, default=dict)  # validated per subtype
    whats_included: Mapped[list] = mapped_column(JSONType, default=list)
    rules: Mapped[str | None] = mapped_column(Text)
    age_min: Mapped[int | None] = mapped_column(Integer)
    # Denormalised from the active ticket types by whoever edits them; null when there are none.
    min_price_npr: Mapped[int | None] = mapped_column(Integer)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False)
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # when it entered review (admin queue order)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    host: Mapped[Host] = relationship(back_populates="listings", lazy=LAZY)
    images: Mapped[list["ListingImage"]] = relationship(
        back_populates="listing",
        order_by="ListingImage.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy=LAZY,
    )
    ticket_types: Mapped[list["TicketType"]] = relationship(
        back_populates="listing",
        order_by="TicketType.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy=LAZY,
    )
    slots: Mapped[list["Slot"]] = relationship(
        back_populates="listing",
        order_by="Slot.starts_at",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy=LAZY,
    )

    __table_args__ = (
        Index("ix_listings_host_status", "host_id", "status"),
        # Public search: only published rows are indexed, which keeps these indexes small.
        # (Swap the lat/lng one for a PostGIS GiST index on geography if volume grows.)
        Index("ix_listings_published_category_starts_at", "category", "starts_at", **_partial("status = 'published'")),
        Index("ix_listings_published_lat_lng", "lat", "lng", **_partial("status = 'published'")),
        Index("ix_listings_status_kind_ends_at", "status", "kind", "ends_at"),
        CheckConstraint("starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at", name="time_order"),
        CheckConstraint("lat IS NULL OR lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lng IS NULL OR lng BETWEEN -180 AND 180", name="lng_range"),
        CheckConstraint("age_min IS NULL OR age_min >= 0", name="age_min_nonneg"),
        CheckConstraint("min_price_npr IS NULL OR min_price_npr >= 0", name="min_price_nonneg"),
    )


class ListingImage(Base):
    """Gallery image (max 5 per listing, enforced by the API)."""

    __tablename__ = "listing_images"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer, default=0)

    listing: Mapped[Listing] = relationship(back_populates="images", lazy=LAZY)


class Slot(Base):
    """A bookable time. Tickets are sold per slot."""

    __tablename__ = "slots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[SlotStatus] = mapped_column(_enum(SlotStatus, "status"), default=SlotStatus.open)

    listing: Mapped[Listing] = relationship(back_populates="slots", lazy=LAZY)
    inventory: Mapped[list["SlotInventory"]] = relationship(
        back_populates="slot", cascade="all, delete-orphan", passive_deletes=True, lazy=LAZY
    )

    __table_args__ = (
        # The unique constraint is also the (listing_id, starts_at) lookup index.
        UniqueConstraint("listing_id", "starts_at", name="uq_slots_listing_starts_at"),
        Index("ix_slots_starts_at", "starts_at"),
        CheckConstraint("ends_at > starts_at", name="time_order"),
    )


class TicketType(Base):
    __tablename__ = "ticket_types"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(500))
    price_npr: Mapped[int] = mapped_column(Integer, default=0)
    capacity: Mapped[int] = mapped_column(Integer)  # per slot
    max_per_user: Mapped[int] = mapped_column(Integer, default=10)  # per slot
    admits: Mapped[int] = mapped_column(Integer, default=1)  # people one ticket admits
    kind: Mapped[TicketKind] = mapped_column(_enum(TicketKind, "kind"), default=TicketKind.standard)
    party_min: Mapped[int | None] = mapped_column(Integer)  # tables / groups
    party_max: Mapped[int | None] = mapped_column(Integer)
    sales_start: Mapped[datetime | None] = mapped_column(UTCDateTime)
    sales_end: Mapped[datetime | None] = mapped_column(UTCDateTime)
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # sold types are deactivated, not deleted

    listing: Mapped[Listing] = relationship(back_populates="ticket_types", lazy=LAZY)

    __table_args__ = (
        CheckConstraint("price_npr >= 0", name="price_nonneg"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
        CheckConstraint("max_per_user > 0", name="max_per_user_positive"),
        CheckConstraint("admits > 0", name="admits_positive"),
        CheckConstraint(
            "(party_min IS NULL OR party_min > 0) AND (party_max IS NULL OR party_max > 0)"
            " AND (party_min IS NULL OR party_max IS NULL OR party_max >= party_min)",
            name="party_range",
        ),
    )


class SlotInventory(Base):
    """Seats sold per (slot, ticket type). Created on first sale; `sold` only changes by conditional UPDATE."""

    __tablename__ = "slot_inventory"

    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("slots.id", ondelete="CASCADE"), primary_key=True)
    ticket_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ticket_types.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    sold: Mapped[int] = mapped_column(Integer, default=0)

    slot: Mapped[Slot] = relationship(back_populates="inventory", lazy=LAZY)
    ticket_type: Mapped[TicketType] = relationship(lazy=LAZY)

    __table_args__ = (CheckConstraint("sold >= 0", name="sold_nonneg"),)


# ----------------------------------------------------------------- bookings and money
class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"))
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("slots.id"))
    status: Mapped[BookingStatus] = mapped_column(_enum(BookingStatus, "status"), default=BookingStatus.pending)
    total_npr: Mapped[int] = mapped_column(Integer, default=0)
    platform_fee_npr: Mapped[int] = mapped_column(Integer, default=0)
    party_size: Mapped[int | None] = mapped_column(Integer)  # tables / groups
    # Same key from the same user returns the same booking (safe client retries).
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # end of the payment hold (pending only)
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_by: Mapped[CancelledBy | None] = mapped_column(_enum(CancelledBy, "cancelled_by"))
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    reminded_24h_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    reminded_2h_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    settled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # payout hold is over, money is withdrawable
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(lazy=LAZY)
    listing: Mapped[Listing] = relationship(lazy=LAZY)
    slot: Mapped[Slot] = relationship(lazy=LAZY)
    tickets: Mapped[list["Ticket"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", passive_deletes=True, lazy=LAZY
    )
    payments: Mapped[list["Payment"]] = relationship(back_populates="booking", lazy=LAZY)
    refunds: Mapped[list["Refund"]] = relationship(back_populates="booking", lazy=LAZY)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_bookings_user_idempotency_key"),
        Index("ix_bookings_listing_status", "listing_id", "status"),
        Index("ix_bookings_slot_status", "slot_id", "status"),
        Index("ix_bookings_user_created_at", "user_id", "created_at"),
        Index("ix_bookings_pending_expires_at", "expires_at", **_partial("status = 'pending'")),
        CheckConstraint("total_npr >= 0", name="total_nonneg"),
        CheckConstraint("platform_fee_npr >= 0 AND platform_fee_npr <= total_npr", name="fee_within_total"),
        CheckConstraint("party_size IS NULL OR party_size > 0", name="party_size_positive"),
    )


class Ticket(Base):
    """One admission ticket. Only sha256(token) is stored; see app/security.py."""

    __tablename__ = "tickets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"))
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("slots.id"))
    ticket_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ticket_types.id"))
    status: Mapped[TicketStatus] = mapped_column(_enum(TicketStatus, "status"), default=TicketStatus.pending)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 hex of the QR token
    token_nonce: Mapped[str] = mapped_column(String(32))  # lets the server re-derive the token for the owner
    admits: Mapped[int] = mapped_column(Integer, default=1)
    unit_price_npr: Mapped[int] = mapped_column(Integer, default=0)
    checked_in_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    checked_in_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    booking: Mapped[Booking] = relationship(back_populates="tickets", lazy=LAZY)
    listing: Mapped[Listing] = relationship(lazy=LAZY)
    slot: Mapped[Slot] = relationship(lazy=LAZY)
    ticket_type: Mapped[TicketType] = relationship(lazy=LAZY)
    checked_in_by_user: Mapped[User | None] = relationship(foreign_keys=[checked_in_by], lazy=LAZY)

    __table_args__ = (
        Index("ix_tickets_listing_status", "listing_id", "status"),
        Index("ix_tickets_slot_status", "slot_id", "status"),
        CheckConstraint("admits > 0", name="admits_positive"),
        CheckConstraint("unit_price_npr >= 0", name="unit_price_nonneg"),
    )


class Payment(Base):
    """One attempt to pay for a booking with a provider."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    provider: Mapped[PaymentProvider] = mapped_column(_enum(PaymentProvider, "provider"))
    status: Mapped[PaymentStatus] = mapped_column(_enum(PaymentStatus, "status"), default=PaymentStatus.initiated)
    amount_npr: Mapped[int] = mapped_column(Integer)
    # Khalti: pidx. eSewa: our transaction_uuid. Unique so a payment is confirmed once.
    provider_ref: Mapped[str] = mapped_column(String(120), unique=True)
    provider_txn_id: Mapped[str | None] = mapped_column(String(120))
    raw: Mapped[dict | None] = mapped_column(JSONType)  # last provider response, for support
    # POST /payments/initiate is idempotent per booking and key.
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    booking: Mapped[Booking] = relationship(back_populates="payments", lazy=LAZY)
    refunds: Mapped[list["Refund"]] = relationship(back_populates="payment", lazy=LAZY)

    __table_args__ = (
        UniqueConstraint("booking_id", "idempotency_key", name="uq_payments_booking_idempotency_key"),
        Index("ix_payments_status_created_at", "status", "created_at"),  # reconcile_payments
        CheckConstraint("amount_npr > 0", name="amount_positive"),
    )


class Refund(Base):
    """Money owed back to the attendee. Providers have no refund API: an admin marks it processed after
    sending the money from the Khalti/eSewa dashboard."""

    __tablename__ = "refunds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    amount_npr: Mapped[int] = mapped_column(Integer)
    status: Mapped[RefundStatus] = mapped_column(_enum(RefundStatus, "status"), default=RefundStatus.pending)
    reason: Mapped[RefundReason] = mapped_column(_enum(RefundReason, "reason"))
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    processed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    booking: Mapped[Booking] = relationship(back_populates="refunds", lazy=LAZY)
    payment: Mapped[Payment] = relationship(back_populates="refunds", lazy=LAZY)

    __table_args__ = (
        Index("ix_refunds_status_created_at", "status", "created_at"),  # admin queue
        CheckConstraint("amount_npr > 0", name="amount_positive"),
    )


class PayoutRequest(Base):
    __tablename__ = "payout_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id"))
    amount_npr: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[PayoutRequestStatus] = mapped_column(
        _enum(PayoutRequestStatus, "status"), default=PayoutRequestStatus.requested
    )
    method: Mapped[PayoutMethod] = mapped_column(_enum(PayoutMethod, "method"))
    account_details: Mapped[dict] = mapped_column(JSONType, default=dict)
    note: Mapped[str | None] = mapped_column(String(500))  # admin note, e.g. the rejection reason
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    host: Mapped[Host] = relationship(lazy=LAZY)
    payout: Mapped["Payout | None"] = relationship(back_populates="request", uselist=False, lazy=LAZY)

    __table_args__ = (
        Index("ix_payout_requests_host_status", "host_id", "status"),
        Index("ix_payout_requests_status_requested_at", "status", "requested_at"),  # admin queue
        CheckConstraint("amount_npr > 0", name="amount_positive"),
    )


class Payout(Base):
    """Money actually sent to a host (one per paid payout request)."""

    __tablename__ = "payouts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id"), index=True)
    payout_request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payout_requests.id"), unique=True)
    amount_npr: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str | None] = mapped_column(String(120))  # bank/wallet transfer id
    paid_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    host: Mapped[Host] = relationship(lazy=LAZY)
    request: Mapped[PayoutRequest] = relationship(back_populates="payout", lazy=LAZY)

    __table_args__ = (CheckConstraint("amount_npr > 0", name="amount_positive"),)


# ----------------------------------------------------------------- engagement and moderation
class SavedItem(Base):
    __tablename__ = "saved_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(lazy=LAZY)
    listing: Mapped[Listing] = relationship(lazy=LAZY)

    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_saved_items_user_listing"),)


class Report(Base):
    """An attendee reporting a listing."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("listings.id"), index=True)
    reporter_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(60))
    details: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[ReportStatus] = mapped_column(_enum(ReportStatus, "status"), default=ReportStatus.open)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    listing: Mapped[Listing] = relationship(lazy=LAZY)
    reporter: Mapped[User] = relationship(foreign_keys=[reporter_user_id], lazy=LAZY)
    resolver: Mapped[User | None] = relationship(foreign_keys=[resolved_by], lazy=LAZY)

    __table_args__ = (Index("ix_reports_status_created_at", "status", "created_at"),)  # admin queue


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    data: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    actor: Mapped[User | None] = relationship(lazy=LAZY)

    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)
