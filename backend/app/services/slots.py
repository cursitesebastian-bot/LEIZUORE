"""Slot generation and Asia/Kathmandu schedule helpers."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Listing, ListingKind, Slot, SlotStatus, TicketType
from app.utils import NPT

WEEKDAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_LABELS = {"sun": "Sun", "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu", "fri": "Fri", "sat": "Sat"}


def _parse_hhmm(raw: str) -> time:
    hh, mm = raw.split(":", 1)
    return time(int(hh), int(mm))


def effective_one_time_end(listing: Listing) -> datetime | None:
    if listing.starts_at is None:
        return None
    if listing.ends_at is not None:
        return listing.ends_at
    return listing.starts_at + timedelta(hours=get_settings().default_event_duration_hours)


async def ensure_one_time_slot(session: AsyncSession, listing: Listing) -> Slot | None:
    """Guarantee a single open slot matching starts_at/ends_at for a one_time listing."""
    if listing.kind != ListingKind.one_time or listing.starts_at is None:
        return None
    end_at = effective_one_time_end(listing)
    existing = list(
        (await session.scalars(select(Slot).where(Slot.listing_id == listing.id).order_by(Slot.starts_at))).all()
    )
    if existing:
        slot = existing[0]
        slot.starts_at = listing.starts_at
        slot.ends_at = end_at
        slot.status = SlotStatus.open
        await session.flush()
        return slot
    slot = Slot(listing_id=listing.id, starts_at=listing.starts_at, ends_at=end_at, status=SlotStatus.open)
    session.add(slot)
    await session.flush()
    return slot


async def ensure_always_on_slots(
    session: AsyncSession,
    listing: Listing,
    *,
    days: int | None = None,
    now: datetime | None = None,
) -> list[Slot]:
    """Generate missing slots for an always_on listing for the next `advance_days` Kathmandu days."""
    if listing.kind != ListingKind.always_on or not listing.schedule:
        return []
    schedule = listing.schedule
    slot_minutes = int(schedule.get("slot_minutes") or 60)
    if slot_minutes <= 0:
        return []
    advance_days = int(days if days is not None else (schedule.get("advance_days") or 30))
    advance_days = max(1, min(advance_days, 60))
    hours = schedule.get("hours") or {}
    blackouts = set(schedule.get("blackout_dates") or [])

    now_npt = (now or datetime.now(UTC)).astimezone(NPT)
    start_day = now_npt.date()
    end_day = start_day + timedelta(days=advance_days)

    range_start_utc = datetime.combine(start_day, time(0, 0), tzinfo=NPT).astimezone(UTC)
    range_end_utc = datetime.combine(end_day + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)

    existing_rows = (
        await session.scalars(
            select(Slot).where(
                Slot.listing_id == listing.id,
                Slot.starts_at >= range_start_utc,
                Slot.starts_at < range_end_utc,
            )
        )
    ).all()
    existing_starts = {row.starts_at for row in existing_rows}

    created: list[Slot] = []
    step = timedelta(minutes=slot_minutes)
    for offset in range(advance_days + 1):
        day = start_day + timedelta(days=offset)
        day_iso = day.isoformat()
        if day_iso in blackouts:
            continue
        day_key = WEEKDAY_KEYS[day.weekday()]
        windows = hours.get(day_key) or []
        for win in windows:
            open_t = _parse_hhmm(win["open"])
            close_t = _parse_hhmm(win["close"])
            cursor_npt = datetime.combine(day, open_t, tzinfo=NPT)
            close_npt = datetime.combine(day, close_t, tzinfo=NPT)
            if close_npt <= cursor_npt:
                continue
            while cursor_npt + step <= close_npt:
                start_utc = cursor_npt.astimezone(UTC)
                end_utc = (cursor_npt + step).astimezone(UTC)
                if start_utc not in existing_starts:
                    slot = Slot(listing_id=listing.id, starts_at=start_utc, ends_at=end_utc, status=SlotStatus.open)
                    session.add(slot)
                    existing_starts.add(start_utc)
                    created.append(slot)
                cursor_npt += step

    if created:
        await session.flush()
    return created


def schedule_summary_for(listing: Listing, now: datetime | None = None) -> dict[str, Any] | None:
    """Compute `{label, open_now, hours_today}` in Asia/Kathmandu for always_on listings."""
    if listing.kind != ListingKind.always_on or not listing.schedule:
        return None
    schedule = listing.schedule
    hours = schedule.get("hours") or {}
    blackouts = set(schedule.get("blackout_dates") or [])
    now_npt = (now or datetime.now(UTC)).astimezone(NPT)
    today_iso = now_npt.date().isoformat()
    day_key = WEEKDAY_KEYS[now_npt.weekday()]
    windows = [] if today_iso in blackouts else (hours.get(day_key) or [])

    open_now = False
    hours_today: str | None = None
    if windows:
        hours_today = ", ".join(f"{w['open']}-{w['close']}" for w in windows)
        now_time = now_npt.time()
        for w in windows:
            if _parse_hhmm(w["open"]) <= now_time < _parse_hhmm(w["close"]):
                open_now = True
                break

    open_days = [k for k in ("sun", "mon", "tue", "wed", "thu", "fri", "sat") if hours.get(k)]
    if len(open_days) == 7:
        label = "Daily, multiple slots"
    elif len(open_days) == 6 and "sat" not in open_days:
        label = "Sun-Fri, multiple slots"
    elif open_days:
        label = f"{len(open_days)} days/wk, multiple slots"
    else:
        label = "By appointment"

    return {"label": label, "open_now": open_now, "hours_today": hours_today}


def sale_status_for(tt: TicketType, now: datetime) -> str:
    if tt.sales_start and now < tt.sales_start:
        return "not_started"
    if tt.sales_end and now > tt.sales_end:
        return "ended"
    return "on_sale"


def compute_slot_view(
    slot: Slot,
    ticket_types: list[TicketType],
    sold_by_type: dict[Any, int],
    now: datetime,
) -> dict[str, Any]:
    """Shape a single Slot response (`status` + `tickets`)."""
    active_types = [t for t in ticket_types if t.is_active]
    ticket_items = []
    any_remaining = False
    for tt in active_types:
        sold = sold_by_type.get(tt.id, 0)
        remaining = max(0, tt.capacity - sold)
        on_sale = sale_status_for(tt, now) == "on_sale" and slot.status == SlotStatus.open and slot.starts_at > now
        if remaining > 0 and on_sale:
            any_remaining = True
        ticket_items.append({"ticket_type_id": tt.id, "remaining": remaining, "on_sale": on_sale})

    if slot.starts_at <= now:
        status = "past"
    elif slot.status == SlotStatus.closed:
        status = "closed"
    elif active_types and not any_remaining:
        status = "sold_out"
    else:
        status = "open"

    return {
        "id": slot.id,
        "starts_at": slot.starts_at,
        "ends_at": slot.ends_at,
        "status": status,
        "tickets": ticket_items,
    }
