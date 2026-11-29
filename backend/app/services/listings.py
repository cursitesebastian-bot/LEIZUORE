"""Public discovery, listing cards/details, slots, public host pages and listing reports."""

from __future__ import annotations

import base64
import hashlib
import json
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.errors import AppError, not_found
from app.models import (
    Booking,
    BookingStatus,
    Host,
    Listing,
    ListingCategory,
    ListingKind,
    ListingStatus,
    Report,
    Slot,
    SlotInventory,
    SlotStatus,
    Ticket,
    TicketStatus,
    User,
    VerificationStatus,
    utcnow,
)
from app.schemas.listings import (
    CancellationPolicy,
    HostCard,
    HostPublicDetail,
    ListingCard,
    ListingDetail,
    ListingImageOut,
    ListingPage,
    ListingSlotsOut,
    ListScope,
    PublicHostListings,
    PublicHostOut,
    ReportIn,
    ScheduleSummary,
    SlotOut,
    SlotTicketOut,
    TicketTypePublic,
)
from app.services.audit import log_action
from app.services.listing_schema import extract_highlights
from app.services.slots import compute_slot_view, effective_one_time_end, sale_status_for, schedule_summary_for
from app.utils import NPT, haversine_km

CACHE_TTL_SECONDS = 60
_CACHE_VER_KEY = "listings:cache_ver"


async def invalidate_listings_cache(redis: Redis | None) -> None:
    if redis is None:
        return
    await redis.incr(_CACHE_VER_KEY)


def encode_cursor(offset: int) -> str:
    raw = json.dumps({"o": offset}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        offset = int(data["o"])
        return max(0, offset)
    except Exception:
        raise AppError(422, "validation_error", "Invalid pagination cursor.", [{"field": "cursor", "message": "Invalid cursor."}]) from None


def parse_dt_param(raw: str | None, field_name: str) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise AppError(
            422,
            "validation_error",
            f"Invalid datetime for {field_name}.",
            [{"field": field_name, "message": "Use ISO 8601 format."}],
        ) from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=NPT)
    return dt.astimezone(UTC)


def parse_date_param(raw: str | None, field_name: str) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise AppError(
            422,
            "validation_error",
            f"Invalid date for {field_name}.",
            [{"field": field_name, "message": "Use YYYY-MM-DD format."}],
        ) from None


def _host_card(host: Host) -> HostCard:
    return HostCard(
        id=host.id,
        name=host.name,
        slug=host.slug,
        type=host.type,
        logo_url=host.logo_url,
        bio=host.bio,
        is_verified=host.verification_status == VerificationStatus.verified,
    )


def _host_public_detail(host: Host) -> HostPublicDetail:
    return HostPublicDetail(
        id=host.id,
        name=host.name,
        slug=host.slug,
        type=host.type,
        logo_url=host.logo_url,
        bio=host.bio,
        is_verified=host.verification_status == VerificationStatus.verified,
        social_links=host.social_links or {},
        phone=host.phone,
        address=host.address,
        lat=host.lat,
        lng=host.lng,
    )


def _size_label(count: int) -> str:
    if count < 50:
        return "Intimate"
    if count < 300:
        return "Medium"
    if count < 1000:
        return "Large"
    return "Huge"


def _time_of_day_bucket(dt_utc: datetime) -> str:
    hour = dt_utc.astimezone(NPT).hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


async def _load_going_counts(session: AsyncSession, listings: list[Listing], now: datetime) -> dict[uuid.UUID, int]:
    """`going` = confirmed ticket people (admits) for one_time; last 7 days confirmed admits for always_on."""
    if not listings:
        return {}
    one_time_ids = [l.id for l in listings if l.kind == ListingKind.one_time]
    always_on_ids = [l.id for l in listings if l.kind == ListingKind.always_on]
    counts: dict[uuid.UUID, int] = defaultdict(int)

    if one_time_ids:
        rows = (
            await session.execute(
                select(Ticket.listing_id, func.coalesce(func.sum(Ticket.admits), 0))
                .join(Booking, Booking.id == Ticket.booking_id)
                .where(
                    Ticket.listing_id.in_(one_time_ids),
                    Booking.status == BookingStatus.confirmed,
                    Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
                )
                .group_by(Ticket.listing_id)
            )
        ).all()
        for lid, total in rows:
            counts[lid] = int(total or 0)

    if always_on_ids:
        week_ago = now - timedelta(days=7)
        rows = (
            await session.execute(
                select(Ticket.listing_id, func.coalesce(func.sum(Ticket.admits), 0))
                .join(Booking, Booking.id == Ticket.booking_id)
                .where(
                    Ticket.listing_id.in_(always_on_ids),
                    Booking.status == BookingStatus.confirmed,
                    Ticket.status.in_([TicketStatus.valid, TicketStatus.checked_in]),
                    Booking.confirmed_at >= week_ago,
                )
                .group_by(Ticket.listing_id)
            )
        ).all()
        for lid, total in rows:
            counts[lid] = int(total or 0)

    return counts


async def _load_upcoming_slots_map(
    session: AsyncSession, listing_ids: list[uuid.UUID], now: datetime
) -> tuple[dict[uuid.UUID, list[Slot]], dict[uuid.UUID, dict[uuid.UUID, int]]]:
    if not listing_ids:
        return {}, {}
    horizon = now + timedelta(days=31)
    slots = (
        await session.scalars(
            select(Slot)
            .where(Slot.listing_id.in_(listing_ids), Slot.starts_at >= now - timedelta(hours=1), Slot.starts_at <= horizon)
            .order_by(Slot.starts_at)
        )
    ).all()
    by_listing: dict[uuid.UUID, list[Slot]] = defaultdict(list)
    slot_ids: list[uuid.UUID] = []
    for s in slots:
        by_listing[s.listing_id].append(s)
        slot_ids.append(s.id)

    inv_map: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(dict)
    if slot_ids:
        inv_rows = (
            await session.scalars(select(SlotInventory).where(SlotInventory.slot_id.in_(slot_ids)))
        ).all()
        for inv in inv_rows:
            inv_map[inv.slot_id][inv.ticket_type_id] = inv.sold
    return by_listing, inv_map


def build_listing_card(
    listing: Listing,
    *,
    going: int,
    slots: list[Slot],
    inv_map: dict[uuid.UUID, dict[uuid.UUID, int]],
    now: datetime,
    lat: float | None = None,
    lng: float | None = None,
    include_week_slots: bool = False,
) -> ListingCard:
    distance_km: float | None = None
    if lat is not None and lng is not None and listing.lat is not None and listing.lng is not None and not listing.is_online:
        distance_km = round(haversine_km(lat, lng, listing.lat, listing.lng), 2)

    active_types = [t for t in listing.ticket_types if t.is_active]
    price_from = min((t.price_npr for t in active_types), default=listing.min_price_npr)
    is_free = (price_from == 0) if price_from is not None else listing.is_free

    future_open_slots = [s for s in slots if s.status == SlotStatus.open and s.starts_at > now]
    next_slot_at = future_open_slots[0].starts_at if future_open_slots else None

    schedule_summary: ScheduleSummary | None = None
    size_label: str | None = None
    popularity_label: str | None = None
    availability: str | None = None
    week_slots: list[datetime] | None = None

    if listing.kind == ListingKind.one_time:
        total_cap = sum(t.capacity for t in active_types)
        size_label = _size_label(max(going, total_cap))
        if active_types and slots:
            primary = slots[0]
            sold_map = inv_map.get(primary.id, {})
            remaining = sum(max(0, t.capacity - sold_map.get(t.id, 0)) for t in active_types)
            if total_cap > 0:
                if remaining <= 0:
                    availability = "sold_out"
                elif remaining <= total_cap * 0.1:
                    availability = "few_left"
                else:
                    availability = "available"
    else:
        raw_summary = schedule_summary_for(listing, now)
        if raw_summary:
            schedule_summary = ScheduleSummary(**raw_summary)
        if going > 0:
            popularity_label = f"{going} booked this week"
        if include_week_slots:
            npt_today = now.astimezone(NPT).date()
            seven_days_end = datetime.combine(npt_today + timedelta(days=7), time(0, 0), tzinfo=NPT).astimezone(UTC)
            week_slots = [s.starts_at for s in future_open_slots if s.starts_at < seven_days_end][:14]

    return ListingCard(
        id=listing.id,
        slug=listing.slug,
        category=listing.category,
        subtype=listing.subtype,
        kind=listing.kind,
        title=listing.title,
        cover_image_url=listing.cover_image_url,
        venue_name=listing.venue_name,
        area=listing.area,
        is_online=listing.is_online,
        starts_at=listing.starts_at if listing.kind == ListingKind.one_time else None,
        ends_at=effective_one_time_end(listing) if listing.kind == ListingKind.one_time else None,
        schedule_summary=schedule_summary,
        next_slot_at=next_slot_at if next_slot_at else (listing.starts_at if listing.kind == ListingKind.one_time else None),
        price_from_npr=price_from,
        is_free=is_free,
        distance_km=distance_km,
        going=going,
        size_label=size_label,
        popularity_label=popularity_label,
        availability=availability,
        highlights=extract_highlights(listing.attributes),
        host=_host_card(listing.host),
        rating=None,
        week_slots=week_slots,
    )


def _matches_filters(
    listing: Listing,
    card: ListingCard,
    slots: list[Slot],
    params: dict[str, Any],
    now: datetime,
) -> bool:
    attrs = listing.attributes or {}

    if params.get("category") and listing.category.value != params["category"]:
        return False
    if params.get("subtype") and listing.subtype != params["subtype"]:
        return False
    if params.get("kind") and listing.kind.value != params["kind"]:
        return False

    q = (params.get("q") or "").strip().lower()
    if q:
        hay = " ".join(
            part
            for part in (listing.title, listing.description, listing.venue_name, listing.area, listing.address, listing.host.name)
            if part
        ).lower()
        if q not in hay:
            return False

    area = (params.get("area") or "").strip().lower()
    if area:
        hay = " ".join(part for part in (listing.area, listing.venue_name, listing.address) if part).lower()
        if area not in hay:
            return False

    if params.get("free") is True and not card.is_free:
        return False
    if params.get("price_min") is not None:
        if card.price_from_npr is None or card.price_from_npr < params["price_min"]:
            return False
    if params.get("price_max") is not None:
        if card.price_from_npr is None or card.price_from_npr > params["price_max"]:
            return False

    if params.get("age") is not None and listing.age_min is not None:
        if listing.age_min > params["age"]:
            return False

    # Date / window filter
    win_from: datetime | None = params.get("from_dt")
    win_to: datetime | None = params.get("to_dt")
    if win_from or win_to:
        if listing.kind == ListingKind.one_time:
            end = effective_one_time_end(listing)
            if listing.starts_at is None or end is None:
                return False
            if win_from and end <= win_from:
                return False
            if win_to and listing.starts_at >= win_to:
                return False
        else:
            # always_on: included if any open slot overlaps window (or schedule has hours on a day in window)
            has_slot = any(
                s.status == SlotStatus.open
                and s.starts_at > now
                and (win_from is None or s.ends_at > win_from)
                and (win_to is None or s.starts_at < win_to)
                for s in slots
            )
            if not has_slot:
                return False

    # Schema-derived attribute filters
    if params.get("difficulty") and attrs.get("difficulty") != params["difficulty"]:
        return False
    if params.get("group_size") is not None:
        gs = params["group_size"]
        gmin = attrs.get("group_min")
        gmax = attrs.get("group_max")
        if gmin is not None and gs < gmin:
            return False
        if gmax is not None and gs > gmax:
            return False
    if params.get("max_duration") is not None:
        dur = attrs.get("duration_minutes")
        if dur is None or dur > params["max_duration"]:
            return False
    if params.get("devices"):
        wanted = {d.strip().lower() for d in params["devices"].split(",") if d.strip()}
        have = {str(d).lower() for d in (attrs.get("devices") or [])}
        if not (wanted & have):
            return False
    if params.get("hourly_max") is not None:
        hr = attrs.get("hourly_rate")
        if hr is None or hr > params["hourly_max"]:
            return False
    if params.get("level") and attrs.get("level") not in (params["level"], "all"):
        return False
    if params.get("setting") and attrs.get("setting") != params["setting"]:
        return False
    if params.get("access") and attrs.get("access") != params["access"]:
        return False
    if params.get("language") and attrs.get("language") != params["language"]:
        return False
    if params.get("genre") and attrs.get("genre") != params["genre"]:
        return False
    if params.get("cuisine"):
        wanted = {c.strip().lower() for c in params["cuisine"].split(",") if c.strip()}
        have = {str(c).lower() for c in (attrs.get("cuisines") or [])}
        if not (wanted & have):
            return False
    if params.get("price_range"):
        wanted_pr = {p.strip() for p in params["price_range"].split(",") if p.strip()}
        pr = str(attrs.get("price_range") or "")
        if pr not in wanted_pr:
            return False
    if params.get("open_now") is True:
        if not (card.schedule_summary and card.schedule_summary.open_now):
            return False
    if params.get("has_offers") is True:
        if not (attrs.get("offers")):
            return False
    if params.get("time_of_day"):
        tod = params["time_of_day"]
        if listing.kind == ListingKind.one_time:
            if not listing.starts_at or _time_of_day_bucket(listing.starts_at) != tod:
                return False
        else:
            if not any(s.status == SlotStatus.open and s.starts_at > now and _time_of_day_bucket(s.starts_at) == tod for s in slots):
                return False
    if params.get("table_tonight") is True:
        npt_now = now.astimezone(NPT)
        tonight_start = max(now, datetime.combine(npt_now.date(), time(17, 0), tzinfo=NPT).astimezone(UTC))
        tonight_end = datetime.combine(npt_now.date() + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)
        if not any(s.status == SlotStatus.open and tonight_start <= s.starts_at < tonight_end for s in slots):
            return False

    return True


def _sort_key(card: ListingCard, sort: str, has_coords: bool, now: datetime):
    sooner_ts = (card.next_slot_at or card.starts_at or now).timestamp()
    if sort == "distance" and has_coords:
        return (card.distance_km if card.distance_km is not None else 1e9, sooner_ts)
    if sort == "soonest":
        return (sooner_ts, -card.going)
    if sort == "price_asc":
        return (card.price_from_npr is None, card.price_from_npr or 0, sooner_ts)
    if sort == "price_desc":
        return (card.price_from_npr is None, -(card.price_from_npr or 0), sooner_ts)
    # trending (default)
    if has_coords:
        dist = card.distance_km if card.distance_km is not None else 0.0
        score = card.going / (1.0 + dist / 10.0)
        return (-score, dist, sooner_ts)
    effective_time = now if card.kind == ListingKind.always_on else (card.starts_at or now)
    return (-card.going, effective_time.timestamp())


async def search_listings(
    session: AsyncSession,
    redis: Redis | None,
    params: dict[str, Any],
) -> ListingPage:
    now = utcnow()
    lat: float | None = params.get("lat")
    lng: float | None = params.get("lng")
    has_coords = lat is not None and lng is not None
    radius_km: float = params.get("radius_km") or 30.0
    include_online: bool = bool(params.get("include_online", False))
    include_week_slots = "week_slots" in {p.strip() for p in (params.get("include") or "").split(",") if p.strip()}
    sort: str = params.get("sort") or "trending"
    limit: int = params.get("limit") or 20
    offset = decode_cursor(params.get("cursor"))

    # Cache lookup (public non-personalised read, 60s TTL)
    cache_key = None
    if redis is not None:
        ver = await redis.get(_CACHE_VER_KEY) or "0"
        norm = {
            k: (v.isoformat() if isinstance(v, datetime) else v)
            for k, v in sorted(params.items())
            if v is not None and v != ""
        }
        digest = hashlib.sha256(json.dumps(norm, sort_keys=True, default=str).encode()).hexdigest()
        cache_key = f"listings:q:{ver}:{digest}"
        cached = await redis.get(cache_key)
        if cached:
            return ListingPage.model_validate_json(cached)

    stmt = (
        select(Listing)
        .options(selectinload(Listing.host), selectinload(Listing.ticket_types))
        .where(Listing.status == ListingStatus.published)
    )
    if params.get("category"):
        stmt = stmt.where(Listing.category == ListingCategory(params["category"]))
    if params.get("subtype"):
        stmt = stmt.where(Listing.subtype == params["subtype"])
    if params.get("kind"):
        stmt = stmt.where(Listing.kind == ListingKind(params["kind"]))

    rows = list((await session.scalars(stmt)).all())
    # Filter ended one_time listings and online exclusion in nearby mode
    candidates: list[Listing] = []
    for item in rows:
        if item.kind == ListingKind.one_time:
            end = effective_one_time_end(item)
            if end is None or end <= now:
                continue
        if has_coords:
            if item.is_online:
                if not include_online:
                    continue
            else:
                if item.lat is None or item.lng is None:
                    continue
                if haversine_km(lat, lng, item.lat, item.lng) > radius_km:
                    continue
        candidates.append(item)

    candidate_ids = [c.id for c in candidates]
    going_map = await _load_going_counts(session, candidates, now)
    slots_map, inv_map = await _load_upcoming_slots_map(session, candidate_ids, now)

    cards: list[ListingCard] = []
    for item in candidates:
        item_slots = slots_map.get(item.id, [])
        card = build_listing_card(
            item,
            going=going_map.get(item.id, 0),
            slots=item_slots,
            inv_map=inv_map,
            now=now,
            lat=lat,
            lng=lng,
            include_week_slots=include_week_slots,
        )
        if _matches_filters(item, card, item_slots, params, now):
            cards.append(card)

    cards.sort(key=lambda c: _sort_key(c, sort, has_coords, now))
    total = len(cards)
    page_items = cards[offset : offset + limit]
    next_cursor = encode_cursor(offset + limit) if offset + limit < total else None

    result = ListingPage(
        items=page_items,
        next_cursor=next_cursor,
        scope=ListScope(
            mode="nearby" if has_coords else "all",
            lat=lat if has_coords else None,
            lng=lng if has_coords else None,
            radius_km=radius_km if has_coords else None,
            total=total,
        ),
    )

    if redis is not None and cache_key is not None:
        # A cached page must never outlive any candidate's end time, even when
        # that candidate is on another page or excluded by a filter.
        expiries = [effective_one_time_end(item) for item in candidates if item.kind == ListingKind.one_time]
        seconds = min((int((end - now).total_seconds()) for end in expiries if end is not None), default=CACHE_TTL_SECONDS)
        ttl = min(CACHE_TTL_SECONDS, seconds)
        if ttl > 0:
            await redis.set(cache_key, result.model_dump_json(), ex=ttl)
    return result


async def get_listing_detail(session: AsyncSession, slug: str) -> ListingDetail:
    now = utcnow()
    listing = await session.scalar(
        select(Listing)
        .options(
            selectinload(Listing.host),
            selectinload(Listing.images),
            selectinload(Listing.ticket_types),
        )
        .where(Listing.slug == slug, Listing.status == ListingStatus.published)
    )
    if listing is None:
        raise not_found("Listing")
    if listing.kind == ListingKind.one_time:
        end = effective_one_time_end(listing)
        if end is None or end <= now:
            raise not_found("Listing")

    going_map = await _load_going_counts(session, [listing], now)
    slots_map, inv_map = await _load_upcoming_slots_map(session, [listing.id], now)
    slots = slots_map.get(listing.id, [])
    card = build_listing_card(
        listing,
        going=going_map.get(listing.id, 0),
        slots=slots,
        inv_map=inv_map,
        now=now,
    )

    active_types = sorted((t for t in listing.ticket_types if t.is_active), key=lambda t: t.position)
    ticket_types_out = [
        TicketTypePublic(
            id=t.id,
            name=t.name,
            description=t.description,
            price_npr=t.price_npr,
            admits=t.admits,
            kind=t.kind,
            max_per_user=t.max_per_user,
            party_min=t.party_min,
            party_max=t.party_max,
            sales_start=t.sales_start,
            sales_end=t.sales_end,
            sale_status=sale_status_for(t, now),
        )
        for t in active_types
    ]

    primary_slot_id: uuid.UUID | None = None
    booking_status = "open"
    if listing.kind == ListingKind.one_time:
        end = effective_one_time_end(listing)
        primary = slots[0] if slots else None
        primary_slot_id = primary.id if primary else None
        if end and end <= now:
            booking_status = "ended"
        elif listing.registration_deadline and now > listing.registration_deadline:
            booking_status = "closed"
        elif primary and primary.status == SlotStatus.closed:
            booking_status = "closed"
        elif card.availability == "sold_out":
            booking_status = "sold_out"
        elif active_types and all(t.sale_status != "on_sale" for t in ticket_types_out):
            booking_status = "closed"
    else:
        open_future = [s for s in slots if s.status == SlotStatus.open and s.starts_at > now]
        if not open_future:
            booking_status = "closed"

    refund_hours = get_settings().refund_cutoff_hours
    policy = CancellationPolicy(
        refund_window_hours=refund_hours,
        text=f"Full refund if cancelled at least {refund_hours} hours before the start. Cancellations inside {refund_hours} hours are non-refundable.",
    )

    return ListingDetail(
        **card.model_dump(exclude={"host"}),
        description=listing.description,
        images=[ListingImageOut(url=img.url, position=img.position) for img in sorted(listing.images, key=lambda i: i.position)],
        address=listing.address,
        lat=listing.lat if not listing.is_online else None,
        lng=listing.lng if not listing.is_online else None,
        attributes=listing.attributes or {},
        whats_included=list(listing.whats_included or []),
        rules=listing.rules,
        age_min=listing.age_min,
        schedule=listing.schedule if listing.kind == ListingKind.always_on else None,
        registration_deadline=listing.registration_deadline,
        ticket_types=ticket_types_out,
        booking_status=booking_status,
        primary_slot_id=primary_slot_id,
        cancellation_policy=policy,
        host=_host_public_detail(listing.host),
    )


async def get_listing_slots(
    session: AsyncSession, slug: str, from_day: date | None, to_day: date | None
) -> ListingSlotsOut:
    now = utcnow()
    today_npt = now.astimezone(NPT).date()
    start_day = from_day or today_npt
    end_day = to_day or (start_day + timedelta(days=6))
    if end_day < start_day:
        raise AppError(422, "validation_error", "'to' must be on or after 'from'.", [{"field": "to", "message": "Must be on or after 'from'."}])
    if (end_day - start_day).days > 31:
        raise AppError(422, "validation_error", "Date range cannot exceed 31 days.", [{"field": "to", "message": "Max span is 31 days."}])

    listing = await session.scalar(
        select(Listing)
        .options(selectinload(Listing.ticket_types))
        .where(Listing.slug == slug, Listing.status == ListingStatus.published)
    )
    if listing is None:
        raise not_found("Listing")
    if listing.kind == ListingKind.one_time:
        end = effective_one_time_end(listing)
        if end is None or end <= now:
            raise not_found("Listing")

    range_start = datetime.combine(start_day, time(0, 0), tzinfo=NPT).astimezone(UTC)
    range_end = datetime.combine(end_day + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)

    slots = list(
        (
            await session.scalars(
                select(Slot)
                .where(Slot.listing_id == listing.id, Slot.starts_at >= range_start, Slot.starts_at < range_end)
                .order_by(Slot.starts_at)
            )
        ).all()
    )
    slot_ids = [s.id for s in slots]
    inv_map: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(dict)
    if slot_ids:
        for inv in (await session.scalars(select(SlotInventory).where(SlotInventory.slot_id.in_(slot_ids)))).all():
            inv_map[inv.slot_id][inv.ticket_type_id] = inv.sold

    active_types = sorted((t for t in listing.ticket_types if t.is_active), key=lambda t: t.position)
    slot_views = []
    for s in slots:
        view = compute_slot_view(s, active_types, inv_map.get(s.id, {}), now)
        slot_views.append(
            SlotOut(
                id=view["id"],
                starts_at=view["starts_at"],
                ends_at=view["ends_at"],
                status=view["status"],
                tickets=[SlotTicketOut(**t) for t in view["tickets"]],
            )
        )
    return ListingSlotsOut(slots=slot_views, timezone="Asia/Kathmandu")


async def get_public_host(session: AsyncSession, slug: str) -> PublicHostOut:
    now = utcnow()
    host = await session.scalar(select(Host).where(Host.slug == slug))
    if host is None:
        raise not_found("Host")

    rows = list(
        (
            await session.scalars(
                select(Listing)
                .options(selectinload(Listing.host), selectinload(Listing.ticket_types))
                .where(Listing.host_id == host.id, Listing.status == ListingStatus.published)
                .order_by(Listing.starts_at.asc().nullslast(), Listing.created_at.desc())
            )
        ).all()
    )
    live = []
    for item in rows:
        if item.kind == ListingKind.one_time:
            end = effective_one_time_end(item)
            if end is None or end <= now:
                continue
        live.append(item)

    going_map = await _load_going_counts(session, live, now)
    slots_map, inv_map = await _load_upcoming_slots_map(session, [l.id for l in live], now)
    upcoming: list[ListingCard] = []
    always_on: list[ListingCard] = []
    for item in live:
        card = build_listing_card(
            item, going=going_map.get(item.id, 0), slots=slots_map.get(item.id, []), inv_map=inv_map, now=now
        )
        if item.kind == ListingKind.one_time:
            upcoming.append(card)
        else:
            always_on.append(card)

    return PublicHostOut(host=_host_public_detail(host), listings=PublicHostListings(upcoming=upcoming, always_on=always_on))


async def create_report(session: AsyncSession, user: User, listing_id: uuid.UUID, body: ReportIn) -> None:
    listing = await session.scalar(
        select(Listing).where(Listing.id == listing_id, Listing.status == ListingStatus.published)
    )
    if listing is None:
        raise not_found("Listing")
    report = Report(
        listing_id=listing.id,
        reporter_user_id=user.id,
        reason=body.reason,
        details=body.details,
    )
    session.add(report)
    await session.flush()
    log_action(session, user, "listing.reported", "report", report.id, {"listing_id": str(listing.id), "reason": body.reason})
