"""Bookings: atomic seat reservation, idempotency, short codes and cancellation/refunds."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.errors import AppError, conflict, forbidden, not_found
from app.models import (
    Booking,
    BookingStatus,
    CancelledBy,
    Host,
    Listing,
    ListingStatus,
    Payment,
    PaymentStatus,
    Refund,
    RefundReason,
    RefundStatus,
    Slot,
    SlotInventory,
    SlotStatus,
    Ticket,
    TicketKind,
    TicketStatus,
    TicketType,
    User,
    VerificationStatus,
    utcnow,
)
from app.queue import enqueue
from app.schemas.bookings import (
    BookingCreateIn,
    BookingListingSummary,
    BookingOut,
    BookingPage,
    BookingPaymentSummary,
    BookingRefundSummary,
    BookingSlotSummary,
    BookingTicketOut,
)
from app.services.audit import log_action
from app.services.listings import decode_cursor, encode_cursor, invalidate_listings_cache
from app.services.slots import sale_status_for
from app.utils import NPT

_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def short_code_from_hash(token_hash: str) -> str:
    val = int(token_hash[:12], 16)
    chars = []
    for _ in range(6):
        chars.append(_CODE_ALPHABET[val % len(_CODE_ALPHABET)])
        val //= len(_CODE_ALPHABET)
    return "".join(chars)


async def _ensure_inventory_row(session: AsyncSession, slot_id: uuid.UUID, ticket_type_id: uuid.UUID) -> None:
    dialect = session.bind.dialect.name if session.bind else "postgresql"
    if dialect == "sqlite":
        stmt = sqlite_insert(SlotInventory).values(slot_id=slot_id, ticket_type_id=ticket_type_id, sold=0).on_conflict_do_nothing()
    else:
        stmt = pg_insert(SlotInventory).values(slot_id=slot_id, ticket_type_id=ticket_type_id, sold=0).on_conflict_do_nothing()
    await session.execute(stmt)


async def reserve_slot_inventory(
    session: AsyncSession,
    *,
    slot_id: uuid.UUID,
    quantities: dict[uuid.UUID, int],
) -> tuple[bool, uuid.UUID | None, int]:
    """Atomically increment SlotInventory.sold in ticket_type_id order (contract section F).

    Returns (ok, failed_ticket_type_id, remaining_if_failed).
    """
    for tt_id in sorted(quantities, key=str):
        qty = quantities[tt_id]
        await _ensure_inventory_row(session, slot_id, tt_id)
        res = await session.execute(
            text(
                "UPDATE slot_inventory SET sold = sold + :q "
                "WHERE slot_id = :s AND ticket_type_id = :t "
                "AND sold + :q <= (SELECT capacity FROM ticket_types WHERE id = :t)"
            ),
            {"q": qty, "s": slot_id.hex if _is_sqlite(session) else slot_id, "t": tt_id.hex if _is_sqlite(session) else tt_id},
        )
        if res.rowcount == 0:
            cap = await session.scalar(select(TicketType.capacity).where(TicketType.id == tt_id))
            sold = await session.scalar(
                select(SlotInventory.sold).where(SlotInventory.slot_id == slot_id, SlotInventory.ticket_type_id == tt_id)
            )
            rem = max(0, (cap or 0) - (sold or 0))
            return False, tt_id, rem
    return True, None, 0


def _is_sqlite(session: AsyncSession) -> bool:
    return (session.bind.dialect.name if session.bind else "") == "sqlite"


async def release_slot_inventory(session: AsyncSession, slot_id: uuid.UUID, quantities: dict[uuid.UUID, int]) -> None:
    for tt_id in sorted(quantities, key=str):
        qty = quantities[tt_id]
        await session.execute(
            update(SlotInventory)
            .where(SlotInventory.slot_id == slot_id, SlotInventory.ticket_type_id == tt_id)
            .values(sold=func.max(0, SlotInventory.sold - qty) if _is_sqlite(session) else func.greatest(0, SlotInventory.sold - qty))
        )


def build_booking_out(booking: Booking, now: datetime | None = None) -> BookingOut:
    from app.security import derive_ticket_token

    now = now or utcnow()
    settings = get_settings()
    listing = booking.listing
    slot = booking.slot

    can_cancel = False
    refund_if_cancelled = 0
    if booking.status in (BookingStatus.pending, BookingStatus.confirmed) and slot.starts_at > now:
        can_cancel = True
        if booking.status == BookingStatus.confirmed and booking.total_npr > 0:
            if slot.starts_at - now >= timedelta(hours=settings.refund_cutoff_hours):
                refund_if_cancelled = booking.total_npr

    tickets_out = []
    for t in booking.tickets:
        show_qr = t.status in (TicketStatus.valid, TicketStatus.checked_in)
        tickets_out.append(
            BookingTicketOut(
                id=t.id,
                ticket_type_id=t.ticket_type_id,
                ticket_type_name=t.ticket_type.name if t.ticket_type else "Ticket",
                status=t.status,
                admits=t.admits,
                unit_price_npr=t.unit_price_npr,
                qr_token=derive_ticket_token(t.id, t.token_nonce) if show_qr else None,
                short_code=short_code_from_hash(t.token_hash),
                checked_in_at=t.checked_in_at,
            )
        )

    latest_payment = sorted(booking.payments, key=lambda p: p.created_at, reverse=True)[0] if booking.payments else None
    latest_refund = sorted(booking.refunds, key=lambda r: r.created_at, reverse=True)[0] if booking.refunds else None

    return BookingOut(
        id=booking.id,
        status=booking.status,
        total_npr=booking.total_npr,
        expires_at=booking.expires_at,
        confirmed_at=booking.confirmed_at,
        cancelled_at=booking.cancelled_at,
        cancelled_by=booking.cancelled_by,
        party_size=booking.party_size,
        listing=BookingListingSummary(
            id=listing.id,
            slug=listing.slug,
            title=listing.title,
            category=listing.category,
            cover_image_url=listing.cover_image_url,
            venue_name=listing.venue_name,
            address=listing.address,
            lat=listing.lat if not listing.is_online else None,
            lng=listing.lng if not listing.is_online else None,
            is_online=listing.is_online,
            online_url=listing.online_url if booking.status == BookingStatus.confirmed else None,
        ),
        slot=BookingSlotSummary(id=slot.id, starts_at=slot.starts_at, ends_at=slot.ends_at),
        tickets=tickets_out,
        payment=BookingPaymentSummary(provider=latest_payment.provider, status=latest_payment.status) if latest_payment else None,
        refund=BookingRefundSummary(status=latest_refund.status, amount_npr=latest_refund.amount_npr) if latest_refund else None,
        can_cancel=can_cancel,
        refund_if_cancelled_npr=refund_if_cancelled,
        created_at=booking.created_at,
    )


async def load_booking_full(session: AsyncSession, booking_id: uuid.UUID) -> Booking | None:
    return await session.scalar(
        select(Booking)
        .options(
            selectinload(Booking.listing),
            selectinload(Booking.slot),
            selectinload(Booking.tickets).selectinload(Ticket.ticket_type),
            selectinload(Booking.payments),
            selectinload(Booking.refunds),
        )
        .where(Booking.id == booking_id)
    )


async def create_booking(
    session: AsyncSession,
    redis: Redis | None,
    user: User,
    body: BookingCreateIn,
    idempotency_key: str,
) -> BookingOut:
    from app.security import new_ticket_credentials

    now = utcnow()
    settings = get_settings()

    # Idempotency check
    existing = await session.scalar(
        select(Booking)
        .options(
            selectinload(Booking.listing),
            selectinload(Booking.slot),
            selectinload(Booking.tickets).selectinload(Ticket.ticket_type),
            selectinload(Booking.payments),
            selectinload(Booking.refunds),
        )
        .where(Booking.user_id == user.id, Booking.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return build_booking_out(existing, now)

    listing = await session.scalar(
        select(Listing)
        .options(selectinload(Listing.host), selectinload(Listing.ticket_types))
        .where(Listing.id == body.listing_id, Listing.status == ListingStatus.published)
    )
    if listing is None:
        raise not_found("Listing")

    slot = await session.scalar(select(Slot).where(Slot.id == body.slot_id, Slot.listing_id == listing.id))
    if slot is None:
        raise not_found("Slot")

    if slot.status != SlotStatus.open or slot.starts_at <= now:
        raise conflict("slot_unavailable", "That time slot is no longer available.")
    if listing.registration_deadline and now > listing.registration_deadline:
        raise conflict("sales_closed", "Registration for this listing has closed.")

    tt_map = {t.id: t for t in listing.ticket_types if t.is_active}
    quantities: dict[uuid.UUID, int] = defaultdict(int)
    for item in body.items:
        if item.ticket_type_id not in tt_map:
            raise not_found("Ticket type")
        quantities[item.ticket_type_id] += item.quantity

    total_npr = 0
    needs_party = False
    for tt_id, qty in quantities.items():
        tt = tt_map[tt_id]
        if sale_status_for(tt, now) != "on_sale":
            raise conflict("sales_closed", f"Sales for '{tt.name}' are closed.")
        total_npr += tt.price_npr * qty
        if tt.kind in (TicketKind.table, TicketKind.group) or tt.party_min is not None or tt.party_max is not None:
            needs_party = True
            if body.party_size is not None:
                if tt.party_min is not None and body.party_size < tt.party_min:
                    raise AppError(
                        422,
                        "validation_error",
                        f"Minimum party size for {tt.name} is {tt.party_min}.",
                        [{"field": "party_size", "message": f"Minimum is {tt.party_min}."}],
                    )
                if tt.party_max is not None and body.party_size > tt.party_max:
                    raise AppError(
                        422,
                        "validation_error",
                        f"Maximum party size for {tt.name} is {tt.party_max}.",
                        [{"field": "party_size", "message": f"Maximum is {tt.party_max}."}],
                    )

    if needs_party and body.party_size is None:
        # Infer party size if single table/group ticket or require it cleanly
        pass

    if total_npr > 0 and listing.host.verification_status != VerificationStatus.verified:
        raise forbidden("host_not_verified")

    # Reserve seats atomically (contract section F)
    ok, failed_tt_id, rem = await reserve_slot_inventory(session, slot_id=slot.id, quantities=quantities)
    if not ok:
        await session.rollback()
        raise conflict(
            "sold_out",
            "Not enough tickets left for that selection." if rem > 0 else "Those tickets are sold out.",
            {"ticket_type_id": str(failed_tt_id), "remaining": rem},
        )

    # Check max_per_user AFTER inventory row lock
    for tt_id, qty in sorted(quantities.items(), key=lambda kv: str(kv[0])):
        tt = tt_map[tt_id]
        prior = await session.scalar(
            select(func.count(Ticket.id))
            .join(Booking, Booking.id == Ticket.booking_id)
            .where(
                Booking.user_id == user.id,
                Booking.slot_id == slot.id,
                Ticket.ticket_type_id == tt_id,
                or_(
                    Booking.status == BookingStatus.confirmed,
                    and_(Booking.status == BookingStatus.pending, Booking.expires_at > now),
                ),
            )
        )
        if (prior or 0) + qty > tt.max_per_user:
            await session.rollback()
            raise conflict(
                "limit_reached",
                f"You can book at most {tt.max_per_user} of '{tt.name}' for this slot.",
                {"max_per_user": tt.max_per_user},
            )

    is_free = total_npr == 0
    fee_npr = 0 if is_free else min(total_npr, (total_npr * listing.host.platform_fee_bps) // 10000)

    booking = Booking(
        user_id=user.id,
        listing_id=listing.id,
        slot_id=slot.id,
        status=BookingStatus.confirmed if is_free else BookingStatus.pending,
        total_npr=total_npr,
        platform_fee_npr=fee_npr,
        party_size=body.party_size,
        idempotency_key=idempotency_key,
        expires_at=None if is_free else now + timedelta(minutes=settings.booking_hold_minutes),
        confirmed_at=now if is_free else None,
    )
    session.add(booking)
    await session.flush()

    for tt_id in sorted(quantities, key=str):
        tt = tt_map[tt_id]
        qty = quantities[tt_id]
        for _ in range(qty):
            t_id = uuid.uuid4()
            nonce, t_hash = new_ticket_credentials(t_id)
            session.add(
                Ticket(
                    id=t_id,
                    booking_id=booking.id,
                    listing_id=listing.id,
                    slot_id=slot.id,
                    ticket_type_id=tt.id,
                    status=TicketStatus.valid if is_free else TicketStatus.pending,
                    token_hash=t_hash,
                    token_nonce=nonce,
                    admits=tt.admits,
                    unit_price_npr=tt.price_npr,
                )
            )

    log_action(
        session,
        user,
        "booking.created",
        "booking",
        booking.id,
        {"listing_id": str(listing.id), "slot_id": str(slot.id), "total_npr": total_npr, "status": booking.status.value},
    )
    await session.commit()

    if is_free:
        await invalidate_listings_cache(redis)
        await enqueue("notify_user", str(user.id), f"Confirmed: {listing.title}", f"Your free booking for {listing.title} is confirmed.")

    full = await load_booking_full(session, booking.id)
    assert full is not None
    return build_booking_out(full, now)


async def get_user_booking(session: AsyncSession, user: User, booking_id: uuid.UUID) -> BookingOut:
    booking = await load_booking_full(session, booking_id)
    if booking is None or booking.user_id != user.id:
        raise not_found("Booking")
    return build_booking_out(booking)


async def list_user_bookings(
    session: AsyncSession,
    user: User,
    *,
    scope: str = "upcoming",
    limit: int = 20,
    cursor: str | None = None,
) -> BookingPage:
    now = utcnow()
    offset = decode_cursor(cursor)

    stmt = (
        select(Booking)
        .join(Slot, Slot.id == Booking.slot_id)
        .options(
            selectinload(Booking.listing),
            selectinload(Booking.slot),
            selectinload(Booking.tickets).selectinload(Ticket.ticket_type),
            selectinload(Booking.payments),
            selectinload(Booking.refunds),
        )
        .where(Booking.user_id == user.id)
    )
    if scope == "upcoming":
        stmt = stmt.where(
            Slot.starts_at >= now,
            or_(
                Booking.status == BookingStatus.confirmed,
                and_(Booking.status == BookingStatus.pending, Booking.expires_at > now),
            ),
        ).order_by(Slot.starts_at.asc())
    elif scope == "past":
        stmt = stmt.where(
            or_(
                Slot.starts_at < now,
                Booking.status.in_([BookingStatus.cancelled, BookingStatus.expired]),
            )
        ).order_by(Slot.starts_at.desc())
    else:
        stmt = stmt.where(
            or_(
                Booking.status != BookingStatus.pending,
                Booking.expires_at > now,
            )
        ).order_by(Booking.created_at.desc())

    rows = list((await session.scalars(stmt.offset(offset).limit(limit + 1))).all())
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    return BookingPage(
        items=[build_booking_out(b, now) for b in page_rows],
        next_cursor=encode_cursor(offset + limit) if has_more else None,
    )


async def cancel_user_booking(
    session: AsyncSession, redis: Redis | None, user: User, booking_id: uuid.UUID
) -> BookingOut:
    now = utcnow()
    settings = get_settings()
    booking = await load_booking_full(session, booking_id)
    if booking is None or booking.user_id != user.id:
        raise not_found("Booking")

    if booking.status not in (BookingStatus.pending, BookingStatus.confirmed) or booking.slot.starts_at <= now:
        raise conflict("cannot_cancel", "This booking cannot be cancelled.")

    was_confirmed = booking.status == BookingStatus.confirmed

    # Atomic status transition guards against double seat release (contract section F)
    res = await session.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status.in_([BookingStatus.pending, BookingStatus.confirmed]))
        .values(
            status=BookingStatus.cancelled,
            cancelled_at=now,
            cancelled_by=CancelledBy.user,
            cancel_reason="Cancelled by attendee",
        )
    )
    if res.rowcount == 0:
        raise conflict("cannot_cancel", "This booking cannot be cancelled.")

    quantities: dict[uuid.UUID, int] = defaultdict(int)
    for t in booking.tickets:
        quantities[t.ticket_type_id] += 1
    await release_slot_inventory(session, booking.slot_id, quantities)
    await session.execute(update(Ticket).where(Ticket.booking_id == booking.id).values(status=TicketStatus.cancelled))

    created_refund = False
    if was_confirmed and booking.total_npr > 0:
        cutoff = timedelta(hours=settings.refund_cutoff_hours)
        if booking.slot.starts_at - now >= cutoff:
            completed_payment = next(
                (p for p in sorted(booking.payments, key=lambda x: x.created_at, reverse=True) if p.status == PaymentStatus.completed),
                None,
            )
            if completed_payment is not None:
                session.add(
                    Refund(
                        booking_id=booking.id,
                        payment_id=completed_payment.id,
                        amount_npr=booking.total_npr,
                        status=RefundStatus.pending,
                        reason=RefundReason.attendee_cancelled,
                    )
                )
                created_refund = True

    log_action(session, user, "booking.cancelled", "booking", booking.id, {"refund": created_refund})
    await session.commit()
    await invalidate_listings_cache(redis)

    if created_refund:
        await enqueue("process_refunds")
        await enqueue(
            "notify_user",
            str(user.id),
            f"Cancelled: {booking.listing.title}",
            f"Your booking for {booking.listing.title} is cancelled. A refund of Rs {booking.total_npr:,} is being processed.",
        )

    session.expire_all()
    updated = await load_booking_full(session, booking.id)
    assert updated is not None
    return build_booking_out(updated, now)
