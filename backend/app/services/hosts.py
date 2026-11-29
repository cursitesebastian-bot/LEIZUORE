"""Host management, listing editor, publishing, bookings/CSV, announcements, check-in & payouts."""

from __future__ import annotations

import csv
import io
import uuid
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.deps import HostAccess, ListingAccess
from app.errors import AppError, conflict, forbidden, not_found
from app.models import (
    Booking,
    BookingStatus,
    CancelledBy,
    Host,
    HostMember,
    HostRole,
    Listing,
    ListingImage,
    ListingKind,
    ListingStatus,
    Payment,
    PaymentStatus,
    PayoutRequest,
    PayoutRequestStatus,
    Refund,
    RefundReason,
    RefundStatus,
    Slot,
    SlotInventory,
    SlotStatus,
    Ticket,
    TicketStatus,
    TicketType,
    User,
    VerificationStatus,
    utcnow,
)
from app.queue import enqueue
from app.schemas.hosts import (
    AnnounceIn,
    AnnounceOut,
    CancelListingIn,
    CheckinAttendeeRow,
    CheckinCounters,
    CheckinListingSummary,
    CheckinOut,
    DashboardNextListing,
    HostBookingRow,
    HostBookingsOut,
    HostBookingsTotals,
    HostCreateIn,
    HostDashboardOut,
    HostListingCreateIn,
    HostListingOut,
    HostListingPage,
    HostListingPatchIn,
    HostListingRowOut,
    HostPatchIn,
    HostPayoutsOut,
    HostPrivateOut,
    HostSlotPreview,
    HostTicketTypeOut,
    HostVerificationIn,
    ListingCan,
    PayoutBalanceOut,
    PayoutCreateIn,
    PayoutRequestOut,
    PublishOut,
    ScanResultOut,
    TeamAddIn,
    TeamMemberOut,
)
from app.security import hash_ticket_token, is_ticket_token
from app.services.audit import log_action
from app.services.auth import find_user
from app.services.bookings import release_slot_inventory
from app.services.listing_schema import get_subtype_spec, validate_attributes
from app.services.listings import decode_cursor, encode_cursor, invalidate_listings_cache
from app.services.slots import ensure_always_on_slots, ensure_one_time_slot
from app.utils import NPT, RESERVED_HOST_SLUGS, normalize_phone, unique_slug


def build_host_private(host: Host, role: HostRole) -> HostPrivateOut:
    s = get_settings()
    can_sell_paid = host.verification_status == VerificationStatus.verified
    return HostPrivateOut(
        id=host.id,
        name=host.name,
        slug=host.slug,
        type=host.type,
        logo_url=host.logo_url,
        bio=host.bio,
        phone=host.phone,
        social_links=host.social_links or {},
        address=host.address,
        lat=host.lat,
        lng=host.lng,
        verification_status=host.verification_status,
        verification_note=host.verification_note,
        platform_fee_bps=host.platform_fee_bps,
        role=role,
        can_sell_paid=can_sell_paid,
        review_required=s.review_unverified_hosts and not can_sell_paid,
    )


async def create_host(session: AsyncSession, user: User, body: HostCreateIn) -> HostPrivateOut:
    slug = await unique_slug(session, Host.slug, body.name, fallback="host", reserved=RESERVED_HOST_SLUGS)
    host = Host(
        name=body.name,
        type=body.type,
        slug=slug,
        logo_url=body.logo_url,
        bio=body.bio,
        phone=body.phone,
        social_links=body.social_links,
        address=body.address,
        lat=body.lat,
        lng=body.lng,
    )
    session.add(host)
    await session.flush()
    session.add(HostMember(host_id=host.id, user_id=user.id, role=HostRole.owner, invited_by=user.id))
    log_action(session, user, "host.created", "host", host.id, {"name": host.name})
    await session.commit()
    return build_host_private(host, HostRole.owner)


async def update_host(session: AsyncSession, access: HostAccess, body: HostPatchIn) -> HostPrivateOut:
    host = access.host
    sent = body.model_fields_set
    for field in ("name", "type", "bio", "phone", "social_links", "address", "lat", "lng", "logo_url"):
        if field in sent:
            setattr(host, field, getattr(body, field))
    log_action(session, access.user, "host.updated", "host", host.id)
    await session.commit()
    return build_host_private(host, access.member_role)


async def submit_verification(session: AsyncSession, access: HostAccess, body: HostVerificationIn) -> HostPrivateOut:
    host = access.host
    host.verification_doc_type = body.doc_type
    host.verification_doc_number = body.doc_number.strip()
    host.verification_document_key = body.document_key.strip()
    host.verification_status = VerificationStatus.pending
    host.verification_note = None
    host.verification_submitted_at = utcnow()
    log_action(session, access.user, "host.verification_submitted", "host", host.id, {"doc_type": body.doc_type})
    await session.commit()
    return build_host_private(host, access.member_role)


async def get_dashboard(session: AsyncSession, access: HostAccess) -> HostDashboardOut:
    now = utcnow()
    host = access.host
    listings = list(
        (await session.scalars(select(Listing).where(Listing.host_id == host.id, Listing.status != ListingStatus.deleted))).all()
    )
    live_listings = sum(1 for l in listings if l.status == ListingStatus.published)
    in_review = sum(1 for l in listings if l.status == ListingStatus.in_review)
    upcoming_listings = sum(
        1
        for l in listings
        if l.status == ListingStatus.published and (l.kind == ListingKind.always_on or (l.starts_at and l.starts_at > now))
    )

    listing_ids = [l.id for l in listings]
    tickets_sold = 0
    gross_npr = 0
    fee_npr = 0
    today_bookings = 0
    checked_in_today = 0

    if listing_ids:
        agg = (
            await session.execute(
                select(
                    func.coalesce(func.sum(Booking.total_npr), 0),
                    func.coalesce(func.sum(Booking.platform_fee_npr), 0),
                ).where(Booking.listing_id.in_(listing_ids), Booking.status == BookingStatus.confirmed)
            )
        ).first()
        if agg:
            gross_npr = int(agg[0] or 0)
            fee_npr = int(agg[1] or 0)

        tickets_sold = int(
            await session.scalar(
                select(func.count(Ticket.id))
                .join(Booking, Booking.id == Ticket.booking_id)
                .where(
                    Ticket.listing_id.in_(listing_ids),
                    Booking.status == BookingStatus.confirmed,
                    Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
                )
            )
            or 0
        )

        today_npt = now.astimezone(NPT).date()
        t_start = datetime.combine(today_npt, time(0, 0), tzinfo=NPT).astimezone(UTC)
        t_end = datetime.combine(today_npt + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)

        today_bookings = int(
            await session.scalar(
                select(func.count(Booking.id))
                .join(Slot, Slot.id == Booking.slot_id)
                .where(
                    Booking.listing_id.in_(listing_ids),
                    Booking.status == BookingStatus.confirmed,
                    Slot.starts_at >= t_start,
                    Slot.starts_at < t_end,
                )
            )
            or 0
        )
        checked_in_today = int(
            await session.scalar(
                select(func.count(Ticket.id)).where(
                    Ticket.listing_id.in_(listing_ids),
                    Ticket.status == TicketStatus.checked_in,
                    Ticket.checked_in_at >= t_start,
                    Ticket.checked_in_at < t_end,
                )
            )
            or 0
        )

    next_one = next(
        (
            l
            for l in sorted(
                (l for l in listings if l.status == ListingStatus.published and l.starts_at and l.starts_at > now),
                key=lambda x: x.starts_at,
            )
        ),
        None,
    )
    next_listing = (
        DashboardNextListing(id=next_one.id, title=next_one.title or "Untitled", starts_at=next_one.starts_at)
        if next_one and next_one.starts_at
        else None
    )

    return HostDashboardOut(
        upcoming_listings=upcoming_listings,
        live_listings=live_listings,
        in_review=in_review,
        tickets_sold=tickets_sold,
        gross_npr=gross_npr,
        fee_npr=fee_npr,
        net_npr=max(0, gross_npr - fee_npr),
        today_bookings=today_bookings,
        checked_in_today=checked_in_today,
        next_listing=next_listing,
    )


def _listing_can(status: ListingStatus, role: HostRole) -> ListingCan:
    if role != HostRole.owner:
        return ListingCan(edit=False, publish=False, pause=False, resume=False, duplicate=False, cancel=False, delete=False)
    return ListingCan(
        edit=status in (ListingStatus.draft, ListingStatus.rejected, ListingStatus.in_review, ListingStatus.published, ListingStatus.paused),
        publish=status in (ListingStatus.draft, ListingStatus.rejected),
        pause=status == ListingStatus.published,
        resume=status == ListingStatus.paused,
        duplicate=status != ListingStatus.deleted,
        cancel=status in (ListingStatus.published, ListingStatus.paused, ListingStatus.in_review),
        delete=status in (ListingStatus.draft, ListingStatus.rejected, ListingStatus.paused, ListingStatus.ended, ListingStatus.cancelled),
    )


async def _listing_metrics(
    session: AsyncSession, listing_ids: list[uuid.UUID], now: datetime
) -> tuple[dict[uuid.UUID, int], dict[uuid.UUID, int], dict[uuid.UUID, datetime | None]]:
    if not listing_ids:
        return {}, {}, {}
    sold_map: dict[uuid.UUID, int] = defaultdict(int)
    rev_map: dict[uuid.UUID, int] = defaultdict(int)
    next_slot_map: dict[uuid.UUID, datetime | None] = {}

    t_rows = (
        await session.execute(
            select(Ticket.listing_id, func.count(Ticket.id))
            .join(Booking, Booking.id == Ticket.booking_id)
            .where(
                Ticket.listing_id.in_(listing_ids),
                Booking.status == BookingStatus.confirmed,
                Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
            )
            .group_by(Ticket.listing_id)
        )
    ).all()
    for lid, cnt in t_rows:
        sold_map[lid] = int(cnt or 0)

    b_rows = (
        await session.execute(
            select(Booking.listing_id, func.coalesce(func.sum(Booking.total_npr), 0))
            .where(Booking.listing_id.in_(listing_ids), Booking.status == BookingStatus.confirmed)
            .group_by(Booking.listing_id)
        )
    ).all()
    for lid, rev in b_rows:
        rev_map[lid] = int(rev or 0)

    s_rows = (
        await session.execute(
            select(Slot.listing_id, func.min(Slot.starts_at))
            .where(Slot.listing_id.in_(listing_ids), Slot.status == SlotStatus.open, Slot.starts_at > now)
            .group_by(Slot.listing_id)
        )
    ).all()
    for lid, dt in s_rows:
        next_slot_map[lid] = dt

    return sold_map, rev_map, next_slot_map


def build_host_listing_row(
    listing: Listing,
    *,
    role: HostRole,
    tickets_sold: int,
    revenue_npr: int,
    next_slot_at: datetime | None,
) -> HostListingRowOut:
    active_cap = sum(t.capacity for t in listing.ticket_types if t.is_active)
    return HostListingRowOut(
        id=listing.id,
        slug=listing.slug,
        title=listing.title,
        category=listing.category,
        subtype=listing.subtype,
        kind=listing.kind,
        status=listing.status,
        rejection_reason=listing.rejection_reason,
        cover_image_url=listing.cover_image_url,
        starts_at=listing.starts_at,
        ends_at=listing.ends_at,
        next_slot_at=next_slot_at,
        tickets_sold=tickets_sold,
        capacity_total=active_cap,
        revenue_npr=revenue_npr if role == HostRole.owner else 0,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
        can=_listing_can(listing.status, role),
    )


async def list_host_listings(
    session: AsyncSession,
    access: HostAccess,
    *,
    status: ListingStatus | None = None,
    q: str | None = None,
    limit: int = 20,
    cursor: str | None = None,
    archive_only: bool = False,
) -> HostListingPage:
    now = utcnow()
    offset = decode_cursor(cursor)
    stmt = (
        select(Listing)
        .options(selectinload(Listing.ticket_types))
        .where(Listing.host_id == access.host.id, Listing.status != ListingStatus.deleted)
    )
    if archive_only:
        stmt = stmt.where(Listing.status.in_([ListingStatus.ended, ListingStatus.cancelled]))
    elif status is not None:
        stmt = stmt.where(Listing.status == status)
    else:
        stmt = stmt.where(Listing.status.notin_([ListingStatus.ended, ListingStatus.cancelled]))

    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Listing.title.ilike(like), Listing.venue_name.ilike(like), Listing.area.ilike(like)))

    stmt = stmt.order_by(Listing.updated_at.desc())
    rows = list((await session.scalars(stmt.offset(offset).limit(limit + 1))).all())
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    sold_map, rev_map, next_map = await _listing_metrics(session, [l.id for l in page_rows], now)
    items = [
        build_host_listing_row(
            l,
            role=access.member_role,
            tickets_sold=sold_map.get(l.id, 0),
            revenue_npr=rev_map.get(l.id, 0),
            next_slot_at=next_map.get(l.id),
        )
        for l in page_rows
    ]
    return HostListingPage(items=items, next_cursor=encode_cursor(offset + limit) if has_more else None)


async def load_host_listing_full(session: AsyncSession, listing_id: uuid.UUID) -> Listing | None:
    return await session.scalar(
        select(Listing)
        .options(
            selectinload(Listing.host),
            selectinload(Listing.images),
            selectinload(Listing.ticket_types),
            selectinload(Listing.slots),
        )
        .where(Listing.id == listing_id, Listing.status != ListingStatus.deleted)
    )


async def build_host_listing_out(session: AsyncSession, listing: Listing, role: HostRole = HostRole.owner) -> HostListingOut:
    now = utcnow()
    sold_map, rev_map, next_map = await _listing_metrics(session, [listing.id], now)
    row = build_host_listing_row(
        listing,
        role=role,
        tickets_sold=sold_map.get(listing.id, 0),
        revenue_npr=rev_map.get(listing.id, 0),
        next_slot_at=next_map.get(listing.id),
    )
    future_slots = [s for s in sorted(listing.slots, key=lambda x: x.starts_at) if s.starts_at >= now - timedelta(hours=1)][:20]
    return HostListingOut(
        **row.model_dump(),
        description=listing.description,
        gallery=[img.url for img in sorted(listing.images, key=lambda i: i.position)],
        venue_name=listing.venue_name,
        address=listing.address,
        area=listing.area,
        lat=listing.lat,
        lng=listing.lng,
        is_online=listing.is_online,
        online_url=listing.online_url,
        registration_deadline=listing.registration_deadline,
        schedule=listing.schedule,
        attributes=listing.attributes or {},
        whats_included=list(listing.whats_included or []),
        rules=listing.rules,
        age_min=listing.age_min,
        ticket_types=[
            HostTicketTypeOut(
                id=t.id,
                name=t.name,
                description=t.description,
                price_npr=t.price_npr,
                capacity=t.capacity,
                max_per_user=t.max_per_user,
                admits=t.admits,
                kind=t.kind,
                party_min=t.party_min,
                party_max=t.party_max,
                sales_start=t.sales_start,
                sales_end=t.sales_end,
                position=t.position,
                is_active=t.is_active,
            )
            for t in sorted(listing.ticket_types, key=lambda x: x.position)
            if t.is_active
        ],
        slots_preview=[HostSlotPreview(id=s.id, starts_at=s.starts_at, ends_at=s.ends_at, status=s.status.value) for s in future_slots],
    )


async def create_listing_draft(session: AsyncSession, access: HostAccess, body: HostListingCreateIn) -> HostListingOut:
    kind = body.kind
    if body.subtype:
        spec = get_subtype_spec(body.category.value, body.subtype)
        if spec is None:
            raise AppError(422, "validation_error", f"Unknown subtype '{body.subtype}' for {body.category.value}.", [{"field": "subtype", "message": "Invalid subtype."}])
        if kind is None:
            kind = ListingKind(spec["default_kind"])
        elif kind.value not in spec["kinds"]:
            raise AppError(422, "validation_error", f"'{body.subtype}' does not support {kind.value}.", [{"field": "kind", "message": "Invalid kind for subtype."}])
    kind = kind or ListingKind.one_time

    title = (body.title or "").strip()
    slug = await unique_slug(session, Listing.slug, title or body.category.value, fallback="listing", always_suffix=True)
    listing = Listing(
        host_id=access.host.id,
        title=title,
        slug=slug,
        category=body.category,
        subtype=body.subtype,
        kind=kind,
        status=ListingStatus.draft,
    )
    session.add(listing)
    log_action(session, access.user, "listing.created", "listing", listing.id)
    await session.commit()
    full = await load_host_listing_full(session, listing.id)
    assert full is not None
    return await build_host_listing_out(session, full, access.member_role)


async def _sync_ticket_types(session: AsyncSession, listing: Listing, incoming: list[Any]) -> bool:
    """Upsert ticket types; never drop below highest slot sold; deactivate sold rows removed from list. Returns True if prices changed."""
    existing_by_id = {t.id: t for t in listing.ticket_types}
    kept_ids: set[uuid.UUID] = set()
    price_changed = False

    # Max sold across all slots per ticket_type_id
    sold_rows = (
        await session.execute(
            select(SlotInventory.ticket_type_id, func.coalesce(func.max(SlotInventory.sold), 0))
            .join(Slot, Slot.id == SlotInventory.slot_id)
            .where(Slot.listing_id == listing.id)
            .group_by(SlotInventory.ticket_type_id)
        )
    ).all()
    max_sold_by_type = {tid: int(mx or 0) for tid, mx in sold_rows}

    for idx, item in enumerate(incoming):
        if item.id and item.id in existing_by_id:
            tt = existing_by_id[item.id]
            kept_ids.add(tt.id)
            max_sold = max_sold_by_type.get(tt.id, 0)
            if item.capacity < max_sold:
                raise AppError(
                    422,
                    "validation_error",
                    f"Capacity for '{item.name}' cannot be less than {max_sold} (already sold).",
                    [{"field": f"ticket_types.{idx}.capacity", "message": f"Must be at least {max_sold}."}],
                )
            if tt.price_npr != item.price_npr:
                price_changed = True
            tt.name = item.name.strip()
            tt.description = item.description
            tt.price_npr = item.price_npr
            tt.capacity = item.capacity
            tt.max_per_user = item.max_per_user
            tt.admits = item.admits
            tt.kind = item.kind
            tt.party_min = item.party_min
            tt.party_max = item.party_max
            tt.sales_start = item.sales_start
            tt.sales_end = item.sales_end
            tt.position = item.position if item.position is not None else idx
            tt.is_active = True
        else:
            price_changed = True
            tt = TicketType(
                listing_id=listing.id,
                name=item.name.strip(),
                description=item.description,
                price_npr=item.price_npr,
                capacity=item.capacity,
                max_per_user=item.max_per_user,
                admits=item.admits,
                kind=item.kind,
                party_min=item.party_min,
                party_max=item.party_max,
                sales_start=item.sales_start,
                sales_end=item.sales_end,
                position=item.position if item.position is not None else idx,
                is_active=True,
            )
            session.add(tt)
            await session.flush()
            kept_ids.add(tt.id)

    for tt in list(listing.ticket_types):
        if tt.id not in kept_ids:
            has_sales = (
                await session.scalar(select(func.count(Ticket.id)).where(Ticket.ticket_type_id == tt.id))
            ) or 0
            if has_sales > 0:
                tt.is_active = False
            else:
                await session.delete(tt)
                price_changed = True

    await session.flush()
    active = list(
        (await session.scalars(select(TicketType).where(TicketType.listing_id == listing.id, TicketType.is_active.is_(True)))).all()
    )
    if active:
        listing.min_price_npr = min(t.price_npr for t in active)
        listing.is_free = listing.min_price_npr == 0
    else:
        listing.min_price_npr = None
        listing.is_free = False
    return price_changed


async def _notify_booked_attendees(session: AsyncSession, listing_id: uuid.UUID, subject: str, body: str) -> int:
    user_ids = list(
        (
            await session.scalars(
                select(Booking.user_id)
                .where(Booking.listing_id == listing_id, Booking.status == BookingStatus.confirmed)
                .distinct()
            )
        ).all()
    )
    for uid in user_ids:
        await enqueue("notify_user", str(uid), subject, body)
    return len(user_ids)


async def update_listing(
    session: AsyncSession, redis: Redis | None, access: ListingAccess, body: HostListingPatchIn
) -> HostListingOut:
    listing = await load_host_listing_full(session, access.listing.id)
    assert listing is not None
    sent = body.model_fields_set
    was_published = listing.status == ListingStatus.published

    sensitive_changed = False
    time_fields = ("starts_at", "ends_at", "schedule")
    place_fields = ("venue_name", "address", "area", "lat", "lng", "is_online")

    next_category = (body.category or listing.category).value
    next_subtype = body.subtype if "subtype" in sent else listing.subtype
    if "attributes" in sent:
        cleaned_attrs = validate_attributes(next_category, next_subtype, body.attributes, require_required=False)
        listing.attributes = cleaned_attrs

    for field in (
        "category",
        "subtype",
        "kind",
        "title",
        "description",
        "cover_image_url",
        "venue_name",
        "address",
        "area",
        "lat",
        "lng",
        "is_online",
        "online_url",
        "starts_at",
        "ends_at",
        "registration_deadline",
        "schedule",
        "whats_included",
        "rules",
        "age_min",
    ):
        if field in sent:
            new_val = getattr(body, field)
            if field in time_fields or field in place_fields:
                if getattr(listing, field) != new_val:
                    sensitive_changed = True
            if field == "title" and new_val is not None:
                new_val = new_val.strip()
            setattr(listing, field, new_val)

    if listing.starts_at and listing.ends_at and listing.ends_at <= listing.starts_at:
        raise AppError(422, "validation_error", "End time must be after start time.", [{"field": "ends_at", "message": "Must be after starts_at."}])

    if "gallery" in sent and body.gallery is not None:
        await session.execute(delete(ListingImage).where(ListingImage.listing_id == listing.id))
        for pos, url in enumerate(body.gallery[:5]):
            session.add(ListingImage(listing_id=listing.id, url=url, position=pos))

    if "ticket_types" in sent and body.ticket_types is not None:
        if await _sync_ticket_types(session, listing, body.ticket_types):
            sensitive_changed = True

    s = get_settings()
    if was_published:
        if listing.kind == ListingKind.one_time and "starts_at" in sent or "ends_at" in sent:
            await ensure_one_time_slot(session, listing)
        elif listing.kind == ListingKind.always_on and "schedule" in sent:
            await ensure_always_on_slots(session, listing)

        if sensitive_changed:
            if access.host.verification_status != VerificationStatus.verified and s.review_unverified_hosts:
                listing.status = ListingStatus.in_review
                listing.submitted_at = utcnow()
            else:
                await _notify_booked_attendees(
                    session,
                    listing.id,
                    f"Update: {listing.title}",
                    f"Details for {listing.title} have changed. Check your booking in ZOURE for the latest time, place or price.",
                )

    listing.updated_at = utcnow()
    log_action(session, access.user, "listing.updated", "listing", listing.id)
    listing_id = listing.id
    await session.commit()
    await invalidate_listings_cache(redis)
    session.expire_all()
    full = await load_host_listing_full(session, listing_id)
    assert full is not None
    return await build_host_listing_out(session, full, access.member_role)


def validate_listing_for_publish(listing: Listing) -> None:
    """Enforce full completeness rules before publishing or approving."""
    errors: list[dict[str, str]] = []
    if not (listing.title or "").strip():
        errors.append({"field": "title", "message": "Title is required."})
    if not listing.subtype or get_subtype_spec(listing.category.value, listing.subtype) is None:
        errors.append({"field": "subtype", "message": "Pick a valid sub-type."})
    if not (listing.description or "").strip():
        errors.append({"field": "description", "message": "Description is required."})
    if not listing.is_online and not (listing.venue_name or "").strip():
        errors.append({"field": "venue_name", "message": "Venue name is required for in-person listings."})
    if not listing.is_online and not ((listing.area or "").strip() or (listing.address or "").strip()):
        errors.append({"field": "area", "message": "Area or address is required."})

    if listing.kind == ListingKind.one_time:
        if listing.starts_at is None:
            errors.append({"field": "starts_at", "message": "Start date and time are required."})
        elif listing.ends_at is not None and listing.ends_at <= listing.starts_at:
            errors.append({"field": "ends_at", "message": "End time must be after start time."})
    else:
        sched = listing.schedule or {}
        hours = sched.get("hours") or {}
        if not any(hours.get(k) for k in ("sun", "mon", "tue", "wed", "thu", "fri", "sat")):
            errors.append({"field": "schedule", "message": "Add opening hours for at least one day."})

    active_types = [t for t in listing.ticket_types if t.is_active]
    if not active_types:
        errors.append({"field": "ticket_types", "message": "Add at least one ticket or booking option."})

    if errors:
        raise AppError(422, "listing_incomplete", errors[0]["message"], errors)

    validate_attributes(listing.category.value, listing.subtype, listing.attributes, require_required=True)


async def publish_listing(session: AsyncSession, redis: Redis | None, access: ListingAccess) -> PublishOut:
    listing = await load_host_listing_full(session, access.listing.id)
    assert listing is not None
    validate_listing_for_publish(listing)

    active_types = [t for t in listing.ticket_types if t.is_active]
    if any(t.price_npr > 0 for t in active_types) and access.host.verification_status != VerificationStatus.verified:
        raise forbidden("host_not_verified")

    now = utcnow()
    s = get_settings()
    if access.host.verification_status == VerificationStatus.verified or not s.review_unverified_hosts:
        listing.status = ListingStatus.published
        listing.published_at = now
        listing.rejection_reason = None
    else:
        listing.status = ListingStatus.in_review
        listing.submitted_at = now
        listing.rejection_reason = None

    if listing.kind == ListingKind.one_time:
        await ensure_one_time_slot(session, listing)
    else:
        await ensure_always_on_slots(session, listing, now=now)

    listing.updated_at = now
    log_action(session, access.user, f"listing.{listing.status.value}", "listing", listing.id)
    await session.commit()
    await invalidate_listings_cache(redis)
    session.expire_all()
    full = await load_host_listing_full(session, listing.id)
    assert full is not None
    return PublishOut(status=full.status, listing=await build_host_listing_out(session, full, access.member_role))


async def pause_or_resume_listing(
    session: AsyncSession, redis: Redis | None, access: ListingAccess, *, target: ListingStatus
) -> HostListingOut:
    listing = access.listing
    if target == ListingStatus.paused and listing.status != ListingStatus.published:
        raise conflict("invalid_state", "Only published listings can be paused.")
    if target == ListingStatus.published and listing.status != ListingStatus.paused:
        raise conflict("invalid_state", "Only paused listings can be resumed.")
    listing.status = target
    listing.updated_at = utcnow()
    log_action(session, access.user, f"listing.{target.value}", "listing", listing.id)
    await session.commit()
    await invalidate_listings_cache(redis)
    full = await load_host_listing_full(session, listing.id)
    assert full is not None
    return await build_host_listing_out(session, full, access.member_role)


async def duplicate_listing(session: AsyncSession, access: ListingAccess) -> HostListingOut:
    src = await load_host_listing_full(session, access.listing.id)
    assert src is not None
    new_title = f"{src.title} (copy)"[:160] if src.title else "Untitled (copy)"
    slug = await unique_slug(session, Listing.slug, new_title, fallback="listing", always_suffix=True)
    copy = Listing(
        host_id=src.host_id,
        title=new_title,
        slug=slug,
        category=src.category,
        subtype=src.subtype,
        kind=src.kind,
        status=ListingStatus.draft,
        description=src.description,
        cover_image_url=src.cover_image_url,
        venue_name=src.venue_name,
        address=src.address,
        area=src.area,
        lat=src.lat,
        lng=src.lng,
        is_online=src.is_online,
        online_url=src.online_url,
        starts_at=None if src.kind == ListingKind.one_time else src.starts_at,
        ends_at=None if src.kind == ListingKind.one_time else src.ends_at,
        registration_deadline=None,
        schedule=src.schedule,
        attributes=dict(src.attributes or {}),
        whats_included=list(src.whats_included or []),
        rules=src.rules,
        age_min=src.age_min,
        min_price_npr=src.min_price_npr,
        is_free=src.is_free,
    )
    session.add(copy)
    await session.flush()

    for img in src.images:
        session.add(ListingImage(listing_id=copy.id, url=img.url, position=img.position))
    for tt in src.ticket_types:
        if tt.is_active:
            session.add(
                TicketType(
                    listing_id=copy.id,
                    name=tt.name,
                    description=tt.description,
                    price_npr=tt.price_npr,
                    capacity=tt.capacity,
                    max_per_user=tt.max_per_user,
                    admits=tt.admits,
                    kind=tt.kind,
                    party_min=tt.party_min,
                    party_max=tt.party_max,
                    position=tt.position,
                )
            )
    log_action(session, access.user, "listing.duplicated", "listing", copy.id, {"source_id": str(src.id)})
    await session.commit()
    full = await load_host_listing_full(session, copy.id)
    assert full is not None
    return await build_host_listing_out(session, full, access.member_role)


async def cancel_listing(
    session: AsyncSession, redis: Redis | None, access: ListingAccess, body: CancelListingIn
) -> HostListingOut:
    now = utcnow()
    listing = access.listing
    if listing.status in (ListingStatus.cancelled, ListingStatus.ended, ListingStatus.deleted):
        raise conflict("invalid_state", "This listing is already closed.")

    bookings = list(
        (
            await session.scalars(
                select(Booking)
                .options(selectinload(Booking.tickets), selectinload(Booking.payments))
                .where(Booking.listing_id == listing.id, Booking.status.in_([BookingStatus.pending, BookingStatus.confirmed]))
            )
        ).all()
    )

    notify_users: set[uuid.UUID] = set()
    refunds_created = 0
    for b in bookings:
        was_confirmed = b.status == BookingStatus.confirmed
        res = await session.execute(
            update(Booking)
            .where(Booking.id == b.id, Booking.status.in_([BookingStatus.pending, BookingStatus.confirmed]))
            .values(
                status=BookingStatus.cancelled,
                cancelled_at=now,
                cancelled_by=CancelledBy.host,
                cancel_reason=body.reason or "Cancelled by host",
            )
        )
        if res.rowcount == 0:
            continue
        qty_map: dict[uuid.UUID, int] = defaultdict(int)
        for t in b.tickets:
            qty_map[t.ticket_type_id] += 1
        await release_slot_inventory(session, b.slot_id, qty_map)
        await session.execute(update(Ticket).where(Ticket.booking_id == b.id).values(status=TicketStatus.cancelled))
        notify_users.add(b.user_id)
        if was_confirmed and b.total_npr > 0:
            paid = next(
                (p for p in sorted(b.payments, key=lambda x: x.created_at, reverse=True) if p.status == PaymentStatus.completed),
                None,
            )
            if paid is not None:
                session.add(
                    Refund(
                        booking_id=b.id,
                        payment_id=paid.id,
                        amount_npr=b.total_npr,
                        status=RefundStatus.pending,
                        reason=RefundReason.host_cancelled,
                    )
                )
                refunds_created += 1

    listing.status = ListingStatus.cancelled
    listing.cancelled_at = now
    listing.updated_at = now
    log_action(session, access.user, "listing.cancelled", "listing", listing.id, {"refunds": refunds_created})
    await session.commit()
    await invalidate_listings_cache(redis)

    if refunds_created:
        await enqueue("process_refunds")
    for uid in notify_users:
        await enqueue(
            "notify_user",
            str(uid),
            f"Cancelled: {listing.title}",
            f"{listing.title} was cancelled by the host. Any paid booking is being refunded in full.",
        )

    full = await load_host_listing_full(session, listing.id)
    assert full is not None
    return await build_host_listing_out(session, full, access.member_role)


async def delete_listing(session: AsyncSession, redis: Redis | None, access: ListingAccess) -> None:
    now = utcnow()
    listing = access.listing
    future_confirmed = await session.scalar(
        select(func.count(Booking.id))
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.listing_id == listing.id,
            Booking.status == BookingStatus.confirmed,
            Slot.starts_at > now,
        )
    )
    if future_confirmed:
        raise conflict("future_bookings", "Cancel this listing first so guests are notified and refunded.")

    listing.status = ListingStatus.deleted
    listing.deleted_at = now
    listing.updated_at = now
    log_action(session, access.user, "listing.deleted", "listing", listing.id)
    await session.commit()
    await invalidate_listings_cache(redis)


# ----------------------------------------------------------------- team & payouts
async def list_team(session: AsyncSession, access: HostAccess) -> list[TeamMemberOut]:
    rows = (
        await session.execute(
            select(HostMember, User)
            .join(User, User.id == HostMember.user_id)
            .where(HostMember.host_id == access.host.id)
            .order_by(HostMember.created_at)
        )
    ).all()
    return [
        TeamMemberOut(
            id=m.id, user_id=u.id, name=u.name, phone=u.phone, email=u.email, role=m.role, created_at=m.created_at
        )
        for m, u in rows
    ]


async def add_team_member(session: AsyncSession, access: HostAccess, body: TeamAddIn) -> TeamMemberOut:
    phone: str | None = None
    email: str | None = None
    if body.phone:
        try:
            phone = normalize_phone(body.phone)
        except ValueError as exc:
            raise AppError(422, "validation_error", str(exc), [{"field": "phone", "message": str(exc)}]) from None
    if body.email:
        email = body.email.strip().lower()

    user = None
    if phone:
        user = await find_user(session, "phone", phone)
    if user is None and email:
        user = await find_user(session, "email", email)
    if user is None:
        user = User(phone=phone, email=email, name=body.name.strip() if body.name else None)
        session.add(user)
        await session.flush()

    existing = await session.scalar(
        select(HostMember).where(HostMember.host_id == access.host.id, HostMember.user_id == user.id)
    )
    if existing is not None:
        raise conflict("already_member", "That person is already on your team.")

    member = HostMember(host_id=access.host.id, user_id=user.id, role=HostRole.staff, invited_by=access.user.id)
    session.add(member)
    log_action(session, access.user, "team.added", "host", access.host.id, {"member_user_id": str(user.id)})
    await session.commit()
    return TeamMemberOut(
        id=member.id, user_id=user.id, name=user.name, phone=user.phone, email=user.email, role=member.role, created_at=member.created_at
    )


async def remove_team_member(session: AsyncSession, access: HostAccess, member_id: uuid.UUID) -> None:
    member = await session.scalar(
        select(HostMember).where(HostMember.id == member_id, HostMember.host_id == access.host.id)
    )
    if member is None:
        raise not_found("Team member")
    if member.role == HostRole.owner:
        raise conflict("cannot_remove_owner", "Owners cannot be removed from the team.")
    await session.delete(member)
    log_action(session, access.user, "team.removed", "host", access.host.id, {"member_id": str(member_id)})
    await session.commit()


async def compute_payout_balance(session: AsyncSession, host_id: uuid.UUID) -> PayoutBalanceOut:
    s = get_settings()
    listing_ids = list((await session.scalars(select(Listing.id).where(Listing.host_id == host_id))).all())
    settled_net = 0
    in_hold = 0
    if listing_ids:
        settled_net = int(
            await session.scalar(
                select(func.coalesce(func.sum(Booking.total_npr - Booking.platform_fee_npr), 0)).where(
                    Booking.listing_id.in_(listing_ids),
                    Booking.status == BookingStatus.confirmed,
                    Booking.settled_at.is_not(None),
                )
            )
            or 0
        )
        in_hold = int(
            await session.scalar(
                select(func.coalesce(func.sum(Booking.total_npr - Booking.platform_fee_npr), 0)).where(
                    Booking.listing_id.in_(listing_ids),
                    Booking.status == BookingStatus.confirmed,
                    Booking.settled_at.is_(None),
                )
            )
            or 0
        )

    requested_npr = int(
        await session.scalar(
            select(func.coalesce(func.sum(PayoutRequest.amount_npr), 0)).where(
                PayoutRequest.host_id == host_id,
                PayoutRequest.status.in_([PayoutRequestStatus.requested, PayoutRequestStatus.approved]),
            )
        )
        or 0
    )
    paid_npr = int(
        await session.scalar(
            select(func.coalesce(func.sum(PayoutRequest.amount_npr), 0)).where(
                PayoutRequest.host_id == host_id,
                PayoutRequest.status == PayoutRequestStatus.paid,
            )
        )
        or 0
    )
    available = max(0, settled_net - requested_npr - paid_npr)
    return PayoutBalanceOut(
        available_npr=available,
        in_hold_npr=in_hold,
        requested_npr=requested_npr,
        paid_npr=paid_npr,
        min_payout_npr=s.min_payout_npr,
        hold_hours=s.payout_hold_hours,
    )


async def get_payouts(session: AsyncSession, access: HostAccess) -> HostPayoutsOut:
    balance = await compute_payout_balance(session, access.host.id)
    rows = list(
        (
            await session.scalars(
                select(PayoutRequest).where(PayoutRequest.host_id == access.host.id).order_by(PayoutRequest.requested_at.desc())
            )
        ).all()
    )
    return HostPayoutsOut(
        balance=balance,
        items=[
            PayoutRequestOut(
                id=r.id,
                amount_npr=r.amount_npr,
                status=r.status,
                method=r.method,
                note=r.note,
                requested_at=r.requested_at,
                processed_at=r.processed_at,
            )
            for r in rows
        ],
    )


async def request_payout(session: AsyncSession, access: HostAccess, body: PayoutCreateIn) -> PayoutRequestOut:
    balance = await compute_payout_balance(session, access.host.id)
    if body.amount_npr < balance.min_payout_npr:
        raise conflict("below_minimum", f"Minimum payout is Rs {balance.min_payout_npr:,}.")
    if body.amount_npr > balance.available_npr:
        raise conflict("insufficient_balance", "Not enough settled balance available for that payout.")
    req = PayoutRequest(
        host_id=access.host.id,
        amount_npr=body.amount_npr,
        method=body.method,
        account_details=body.account,
    )
    session.add(req)
    log_action(session, access.user, "payout.requested", "payout_request", req.id, {"amount_npr": body.amount_npr})
    await session.commit()
    return PayoutRequestOut(
        id=req.id,
        amount_npr=req.amount_npr,
        status=req.status,
        method=req.method,
        note=req.note,
        requested_at=req.requested_at,
        processed_at=req.processed_at,
    )


# ----------------------------------------------------------------- bookings, csv, announce, checkin
def _ticket_summary(tickets: list[Ticket]) -> str:
    grouped: dict[str, int] = defaultdict(int)
    for t in tickets:
        grouped[t.ticket_type.name if t.ticket_type else "Ticket"] += 1
    return ", ".join(f"{cnt}x {name}" for name, cnt in grouped.items())


async def list_listing_bookings(
    session: AsyncSession,
    access: ListingAccess,
    *,
    q: str | None = None,
    status: BookingStatus | None = None,
    slot_id: uuid.UUID | None = None,
    limit: int = 20,
    cursor: str | None = None,
) -> HostBookingsOut:
    offset = decode_cursor(cursor)
    stmt = (
        select(Booking)
        .join(User, User.id == Booking.user_id)
        .join(Slot, Slot.id == Booking.slot_id)
        .options(
            selectinload(Booking.user),
            selectinload(Booking.slot),
            selectinload(Booking.tickets).selectinload(Ticket.ticket_type),
        )
        .where(Booking.listing_id == access.listing.id)
    )
    if status is not None:
        stmt = stmt.where(Booking.status == status)
    if slot_id is not None:
        stmt = stmt.where(Booking.slot_id == slot_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.name.ilike(like), User.phone.ilike(like), User.email.ilike(like)))

    all_rows = list((await session.scalars(stmt.order_by(Booking.created_at.desc()))).all())
    totals = HostBookingsTotals(
        bookings=len(all_rows),
        tickets=sum(len(b.tickets) for b in all_rows),
        revenue_npr=sum(b.total_npr for b in all_rows if b.status == BookingStatus.confirmed),
    )
    page_rows = all_rows[offset : offset + limit]
    items = [
        HostBookingRow(
            booking_id=b.id,
            attendee_name=b.user.name,
            attendee_phone=b.user.phone,
            attendee_email=b.user.email,
            ticket_summary=_ticket_summary(b.tickets),
            tickets=len(b.tickets),
            status=b.status,
            total_npr=b.total_npr,
            slot_starts_at=b.slot.starts_at,
            checked_in=sum(1 for t in b.tickets if t.status == TicketStatus.checked_in),
            created_at=b.created_at,
        )
        for b in page_rows
    ]
    return HostBookingsOut(
        items=items,
        next_cursor=encode_cursor(offset + limit) if offset + limit < len(all_rows) else None,
        totals=totals,
    )


def _csv_safe(val: Any) -> str:
    text_val = "" if val is None else str(val)
    if text_val and text_val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text_val
    return text_val


async def export_bookings_csv(
    session: AsyncSession,
    access: ListingAccess,
    *,
    q: str | None = None,
    status: BookingStatus | None = None,
    slot_id: uuid.UUID | None = None,
) -> bytes:
    data = await list_listing_bookings(session, access, q=q, status=status, slot_id=slot_id, limit=10000, cursor=None)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Booking ID", "Attendee", "Phone", "Email", "Tickets", "Count", "Status", "Total NPR", "Slot (NPT)", "Checked in", "Booked at (NPT)"])
    for row in data.items:
        writer.writerow(
            [
                _csv_safe(row.booking_id),
                _csv_safe(row.attendee_name),
                _csv_safe(row.attendee_phone),
                _csv_safe(row.attendee_email),
                _csv_safe(row.ticket_summary),
                row.tickets,
                row.status.value,
                row.total_npr,
                row.slot_starts_at.astimezone(NPT).strftime("%Y-%m-%d %H:%M"),
                row.checked_in,
                row.created_at.astimezone(NPT).strftime("%Y-%m-%d %H:%M"),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


async def announce_to_attendees(session: AsyncSession, access: ListingAccess, body: AnnounceIn) -> AnnounceOut:
    stmt = (
        select(Booking.user_id)
        .where(Booking.listing_id == access.listing.id, Booking.status == BookingStatus.confirmed)
        .distinct()
    )
    if body.slot_id is not None:
        stmt = stmt.where(Booking.slot_id == body.slot_id)
    user_ids = list((await session.scalars(stmt)).all())
    for uid in user_ids:
        await enqueue("notify_user", str(uid), f"Message from {access.host.name}: {access.listing.title}", body.message)
    log_action(session, access.user, "listing.announced", "listing", access.listing.id, {"recipients": len(user_ids)})
    await session.commit()
    return AnnounceOut(recipients=len(user_ids))


def _mask_phone(phone: str | None, role: HostRole) -> str | None:
    if not phone or role == HostRole.owner:
        return phone
    return ("*" * max(0, len(phone) - 4)) + phone[-4:]


def _today_npt_bounds(now: datetime) -> tuple[datetime, datetime]:
    today = now.astimezone(NPT).date()
    start = datetime.combine(today, time(0, 0), tzinfo=NPT).astimezone(UTC)
    end = datetime.combine(today + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)
    return start, end


async def get_checkin_state(
    session: AsyncSession, access: ListingAccess, *, slot_id: uuid.UUID | None = None, q: str | None = None
) -> CheckinOut:
    now = utcnow()
    t_start, t_end = _today_npt_bounds(now)
    today_slots = list(
        (
            await session.scalars(
                select(Slot)
                .where(Slot.listing_id == access.listing.id, Slot.starts_at >= t_start, Slot.starts_at < t_end)
                .order_by(Slot.starts_at)
            )
        ).all()
    )
    if not today_slots:
        today_slots = list(
            (await session.scalars(select(Slot).where(Slot.listing_id == access.listing.id).order_by(Slot.starts_at).limit(5))).all()
        )
    active_slot_id = slot_id or (today_slots[0].id if today_slots else None)

    ticket_stmt = (
        select(Ticket)
        .join(Booking, Booking.id == Ticket.booking_id)
        .join(User, User.id == Booking.user_id)
        .options(selectinload(Ticket.booking).selectinload(Booking.user), selectinload(Ticket.ticket_type))
        .where(
            Ticket.listing_id == access.listing.id,
            Booking.status == BookingStatus.confirmed,
            Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
        )
    )
    if active_slot_id:
        ticket_stmt = ticket_stmt.where(Ticket.slot_id == active_slot_id)
    all_tickets = list((await session.scalars(ticket_stmt)).all())

    total = len(all_tickets)
    checked_in = sum(1 for t in all_tickets if t.status == TicketStatus.checked_in)

    q_norm = (q or "").strip().lower()
    attendees: list[CheckinAttendeeRow] = []
    for t in all_tickets:
        u = t.booking.user
        if q_norm:
            hay = f"{u.name or ''} {u.phone or ''}".lower()
            if q_norm not in hay:
                continue
        attendees.append(
            CheckinAttendeeRow(
                ticket_id=t.id,
                booking_id=t.booking_id,
                name=u.name,
                phone=_mask_phone(u.phone, access.member_role),
                ticket_type=t.ticket_type.name if t.ticket_type else "Ticket",
                admits=t.admits,
                status=t.status,
                checked_in_at=t.checked_in_at,
            )
        )

    recent = sorted(
        [a for a in attendees if a.status == TicketStatus.checked_in and a.checked_in_at],
        key=lambda x: x.checked_in_at,
        reverse=True,
    )[:10]

    return CheckinOut(
        listing=CheckinListingSummary(id=access.listing.id, title=access.listing.title, category=access.listing.category),
        slots=[HostSlotPreview(id=s.id, starts_at=s.starts_at, ends_at=s.ends_at, status=s.status.value) for s in today_slots],
        slot_id=active_slot_id,
        counters=CheckinCounters(checked_in=checked_in, total=total),
        attendees=attendees[:100],
        recent=recent,
    )


async def _slot_counters(session: AsyncSession, listing_id: uuid.UUID, slot_id: uuid.UUID | None) -> CheckinCounters:
    stmt = (
        select(Ticket.status)
        .join(Booking, Booking.id == Ticket.booking_id)
        .where(
            Ticket.listing_id == listing_id,
            Booking.status == BookingStatus.confirmed,
            Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
        )
    )
    if slot_id:
        stmt = stmt.where(Ticket.slot_id == slot_id)
    statuses = list((await session.scalars(stmt)).all())
    return CheckinCounters(checked_in=sum(1 for s in statuses if s == TicketStatus.checked_in), total=len(statuses))


async def _classify_and_checkin_ticket(
    session: AsyncSession,
    access: ListingAccess,
    *,
    where_clause: str,
    bind_params: dict[str, Any],
    lookup_stmt,
) -> ScanResultOut:
    now = utcnow()
    t_start, t_end = _today_npt_bounds(now)
    is_sqlite = (session.bind.dialect.name if session.bind else "") == "sqlite"

    params = {
        **bind_params,
        "now": now,
        "uid": access.user.id.hex if is_sqlite else access.user.id,
        "lid": access.listing.id.hex if is_sqlite else access.listing.id,
        "t_start": t_start,
        "t_end": t_end,
    }
    res = await session.execute(
        text(
            f"UPDATE tickets SET status = 'checked_in', checked_in_at = :now, checked_in_by = :uid "
            f"WHERE {where_clause} AND listing_id = :lid AND status = 'valid' "
            f"AND booking_id IN (SELECT id FROM bookings WHERE status = 'confirmed') "
            f"AND slot_id IN (SELECT id FROM slots WHERE starts_at >= :t_start AND starts_at < :t_end)"
        ),
        params,
    )
    if res.rowcount == 1:
        await session.commit()
        ticket = await session.scalar(lookup_stmt)
        assert ticket is not None
        counters = await _slot_counters(session, access.listing.id, ticket.slot_id)
        return ScanResultOut(
            result="valid",
            message="Valid, checked in.",
            attendee_name=ticket.booking.user.name,
            ticket_type=ticket.ticket_type.name if ticket.ticket_type else "Ticket",
            admits=ticket.admits,
            checked_in_at=ticket.checked_in_at,
            counters=counters,
        )

    ticket = await session.scalar(lookup_stmt)
    if ticket is None:
        counters = await _slot_counters(session, access.listing.id, None)
        return ScanResultOut(result="not_found", message="Ticket not found.", counters=counters)

    counters = await _slot_counters(session, access.listing.id, ticket.slot_id if ticket.listing_id == access.listing.id else None)
    if ticket.listing_id != access.listing.id:
        return ScanResultOut(result="wrong_event", message="This ticket is for a different listing.", counters=counters)
    if ticket.status == TicketStatus.cancelled or ticket.booking.status != BookingStatus.confirmed:
        return ScanResultOut(
            result="cancelled",
            message="This ticket was cancelled.",
            attendee_name=ticket.booking.user.name,
            ticket_type=ticket.ticket_type.name if ticket.ticket_type else "Ticket",
            counters=counters,
        )
    if ticket.status == TicketStatus.checked_in:
        at_str = ticket.checked_in_at.astimezone(NPT).strftime("%I:%M %p").lstrip("0") if ticket.checked_in_at else ""
        return ScanResultOut(
            result="already_used",
            message=f"Already used at {at_str}." if at_str else "Already checked in.",
            attendee_name=ticket.booking.user.name,
            ticket_type=ticket.ticket_type.name if ticket.ticket_type else "Ticket",
            admits=ticket.admits,
            checked_in_at=ticket.checked_in_at,
            counters=counters,
        )
    # Must be valid but slot is not today
    return ScanResultOut(
        result="not_today",
        message="This ticket is not scheduled for today.",
        attendee_name=ticket.booking.user.name,
        ticket_type=ticket.ticket_type.name if ticket.ticket_type else "Ticket",
        admits=ticket.admits,
        counters=counters,
    )


async def scan_ticket(session: AsyncSession, access: ListingAccess, token: str) -> ScanResultOut:
    token = token.strip()
    if not is_ticket_token(token):
        counters = await _slot_counters(session, access.listing.id, None)
        return ScanResultOut(result="not_found", message="Not a valid ZOURE ticket code.", counters=counters)

    t_hash = hash_ticket_token(token)
    lookup = (
        select(Ticket)
        .options(selectinload(Ticket.booking).selectinload(Booking.user), selectinload(Ticket.ticket_type), selectinload(Ticket.slot))
        .where(Ticket.token_hash == t_hash)
    )
    return await _classify_and_checkin_ticket(
        session,
        access,
        where_clause="token_hash = :th",
        bind_params={"th": t_hash},
        lookup_stmt=lookup,
    )


async def manual_checkin_ticket(session: AsyncSession, access: ListingAccess, ticket_id: uuid.UUID) -> ScanResultOut:
    is_sqlite = (session.bind.dialect.name if session.bind else "") == "sqlite"
    lookup = (
        select(Ticket)
        .options(selectinload(Ticket.booking).selectinload(Booking.user), selectinload(Ticket.ticket_type), selectinload(Ticket.slot))
        .where(Ticket.id == ticket_id)
    )
    return await _classify_and_checkin_ticket(
        session,
        access,
        where_clause="id = :tid",
        bind_params={"tid": ticket_id.hex if is_sqlite else ticket_id},
        lookup_stmt=lookup,
    )
