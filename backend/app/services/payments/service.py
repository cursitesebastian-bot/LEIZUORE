"""Payment initiation, callback verification, reconciliation and refunds (Khalti, eSewa, mock)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.errors import AppError, bad_request, conflict, not_found
from app.models import (
    Booking,
    BookingStatus,
    Payment,
    PaymentProvider,
    PaymentStatus,
    Refund,
    RefundReason,
    RefundStatus,
    Ticket,
    TicketStatus,
    User,
    utcnow,
)
from app.queue import enqueue
from app.schemas.bookings import PaymentActionOut, PaymentInitiateIn, PaymentInitiationOut, PaymentRefreshOut
from app.services.audit import log_action
from app.services.bookings import build_booking_out, load_booking_full, reserve_slot_inventory
from app.services.listings import invalidate_listings_cache

log = structlog.get_logger()


def _esewa_signature(message: str, secret_key: str) -> str:
    digest = hmac.new(secret_key.encode(), message.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest).decode()


def _build_esewa_action(booking: Booking, transaction_uuid: str) -> PaymentActionOut:
    s = get_settings()
    api_base = s.api_public_url.rstrip("/")
    total = str(booking.total_npr)
    signed_fields = "total_amount,transaction_uuid,product_code"
    msg = f"total_amount={total},transaction_uuid={transaction_uuid},product_code={s.esewa_product_code}"
    fields = {
        "amount": total,
        "tax_amount": "0",
        "total_amount": total,
        "transaction_uuid": transaction_uuid,
        "product_code": s.esewa_product_code,
        "product_service_charge": "0",
        "product_delivery_charge": "0",
        "success_url": f"{api_base}/api/v1/payments/esewa/success",
        "failure_url": f"{api_base}/api/v1/payments/esewa/failure",
        "signed_field_names": signed_fields,
        "signature": _esewa_signature(msg, s.esewa_secret_key),
    }
    return PaymentActionOut(type="form_post", url=s.esewa_form_url, fields=fields)


def _action_for_payment(payment: Payment, booking: Booking) -> PaymentActionOut:
    s = get_settings()
    if payment.provider == PaymentProvider.mock:
        return PaymentActionOut(
            type="redirect",
            url=f"{s.frontend_origin}/checkout/{booking.id}?mock_payment_id={payment.id}",
        )
    if payment.provider == PaymentProvider.esewa:
        return _build_esewa_action(booking, payment.provider_ref)
    payment_url = (payment.raw or {}).get("payment_url") or f"{s.frontend_origin}/checkout/{booking.id}/result?status=pending"
    return PaymentActionOut(type="redirect", url=payment_url)


async def initiate_payment(
    session: AsyncSession,
    user: User,
    body: PaymentInitiateIn,
    idempotency_key: str,
) -> PaymentInitiationOut:
    s = get_settings()
    now = utcnow()

    if body.provider == PaymentProvider.mock and (s.payments_mode != "mock" or s.environment == "production"):
        raise bad_request("provider_unavailable", "Mock payments are not enabled.")

    booking = await session.scalar(
        select(Booking).options(selectinload(Booking.listing)).where(Booking.id == body.booking_id)
    )
    if booking is None or booking.user_id != user.id:
        raise not_found("Booking")

    existing = await session.scalar(
        select(Payment).where(Payment.booking_id == booking.id, Payment.idempotency_key == idempotency_key)
    )
    if existing is not None:
        return PaymentInitiationOut(
            payment_id=existing.id,
            provider=existing.provider,
            amount_npr=existing.amount_npr,
            expires_at=booking.expires_at or now,
            action=_action_for_payment(existing, booking),
        )

    if booking.status != BookingStatus.pending or (booking.expires_at and booking.expires_at <= now):
        raise conflict("booking_expired", "This booking hold has expired or is no longer payable.")
    if booking.total_npr <= 0:
        raise bad_request("free_booking", "Free bookings do not require payment.")

    # Reuse live initiated payment for same booking + provider if one exists
    live_existing = await session.scalar(
        select(Payment).where(
            Payment.booking_id == booking.id,
            Payment.provider == body.provider,
            Payment.status == PaymentStatus.initiated,
        )
    )
    if live_existing is not None:
        return PaymentInitiationOut(
            payment_id=live_existing.id,
            provider=live_existing.provider,
            amount_npr=live_existing.amount_npr,
            expires_at=booking.expires_at or now,
            action=_action_for_payment(live_existing, booking),
        )

    raw_payload: dict[str, Any] = {}
    provider_txn_id: str | None = None

    if body.provider == PaymentProvider.mock:
        provider_ref = f"mock-{uuid.uuid4().hex[:12]}"
    elif body.provider == PaymentProvider.esewa:
        provider_ref = f"{booking.id}-{secrets.token_hex(4)}"
    elif body.provider == PaymentProvider.khalti:
        if not s.khalti_secret_key:
            raise AppError(502, "payment_gateway_error", "Khalti is not configured.")
        api_base = s.api_public_url.rstrip("/")
        payload = {
            "return_url": f"{api_base}/api/v1/payments/khalti/return",
            "website_url": s.frontend_origin,
            "amount": booking.total_npr * 100,
            "purchase_order_id": str(booking.id),
            "purchase_order_name": (booking.listing.title or "ZOURE booking")[:80],
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{s.khalti_base_url.rstrip('/')}/epayment/initiate/",
                    json=payload,
                    headers={"Authorization": f"key {s.khalti_secret_key}"},
                )
        except httpx.HTTPError as exc:
            log.warning("khalti_initiate_http_error", error=repr(exc))
            raise AppError(502, "payment_gateway_error", "Could not reach Khalti. Try again.") from None
        if resp.status_code >= 400:
            log.warning("khalti_initiate_rejected", status=resp.status_code, body=resp.text[:300])
            raise AppError(502, "payment_gateway_error", "Khalti could not start this payment.")
        raw_payload = resp.json()
        provider_ref = raw_payload["pidx"]
    else:
        raise bad_request("unsupported_provider", "Unsupported payment provider.")

    payment = Payment(
        booking_id=booking.id,
        provider=body.provider,
        status=PaymentStatus.initiated,
        amount_npr=booking.total_npr,
        provider_ref=provider_ref,
        provider_txn_id=provider_txn_id,
        raw=raw_payload or None,
        idempotency_key=idempotency_key,
    )
    session.add(payment)
    await session.flush()
    await session.commit()

    return PaymentInitiationOut(
        payment_id=payment.id,
        provider=payment.provider,
        amount_npr=payment.amount_npr,
        expires_at=booking.expires_at or now,
        action=_action_for_payment(payment, booking),
    )


async def confirm_payment(
    session: AsyncSession,
    redis: Redis | None,
    payment: Payment,
    *,
    provider_txn_id: str | None = None,
    raw: dict[str, Any] | None = None,
) -> str:
    """Complete an initiated payment and confirm its booking (handling expired holds / late payments).

    Returns result status string: "confirmed" or "failed" (or "late_refunded").
    """
    now = utcnow()
    res = await session.execute(
        update(Payment)
        .where(Payment.id == payment.id, Payment.status == PaymentStatus.initiated)
        .values(
            status=PaymentStatus.completed,
            completed_at=now,
            provider_txn_id=provider_txn_id or payment.provider_txn_id,
            raw=raw if raw is not None else payment.raw,
        )
    )
    if res.rowcount == 0:
        # Already completed or failed; check current booking state
        booking = await session.get(Booking, payment.booking_id)
        if booking and booking.status == BookingStatus.confirmed:
            return "confirmed"
        return "failed"

    booking = await load_booking_full(session, payment.booking_id)
    assert booking is not None

    # Normal path: pending -> confirmed
    bres = await session.execute(
        update(Booking)
        .where(Booking.id == booking.id, Booking.status == BookingStatus.pending)
        .values(status=BookingStatus.confirmed, confirmed_at=now, expires_at=None)
    )
    if bres.rowcount == 1:
        await session.execute(update(Ticket).where(Ticket.booking_id == booking.id).values(status=TicketStatus.valid))
        log_action(session, None, "payment.completed", "booking", booking.id, {"payment_id": str(payment.id)})
        await session.commit()
        await invalidate_listings_cache(redis)
        await enqueue(
            "notify_user",
            str(booking.user_id),
            f"Tickets confirmed: {booking.listing.title}",
            f"Your payment of Rs {booking.total_npr:,} is confirmed. Your QR tickets are ready.",
        )
        return "confirmed"

    # Already confirmed by an earlier attempt
    if booking.status == BookingStatus.confirmed:
        await session.commit()
        return "confirmed"

    # Late payment on expired booking: try to re-reserve seats if slot hasn't started
    if booking.status == BookingStatus.expired and booking.slot.starts_at > now:
        quantities: dict[uuid.UUID, int] = defaultdict(int)
        for t in booking.tickets:
            quantities[t.ticket_type_id] += 1
        ok, _, _ = await reserve_slot_inventory(session, slot_id=booking.slot_id, quantities=quantities)
        if ok:
            r2 = await session.execute(
                update(Booking)
                .where(Booking.id == booking.id, Booking.status == BookingStatus.expired)
                .values(status=BookingStatus.confirmed, confirmed_at=now, expires_at=None)
            )
            if r2.rowcount == 1:
                await session.execute(
                    update(Ticket).where(Ticket.booking_id == booking.id).values(status=TicketStatus.valid)
                )
                log_action(session, None, "payment.late_recovered", "booking", booking.id, {"payment_id": str(payment.id)})
                await session.commit()
                await invalidate_listings_cache(redis)
                await enqueue(
                    "notify_user",
                    str(booking.user_id),
                    f"Tickets confirmed: {booking.listing.title}",
                    f"Your payment of Rs {booking.total_npr:,} is confirmed. Your QR tickets are ready.",
                )
                return "confirmed"

    # Could not confirm (sold out, cancelled, or slot started) -> queue late_payment refund
    session.add(
        Refund(
            booking_id=booking.id,
            payment_id=payment.id,
            amount_npr=payment.amount_npr,
            status=RefundStatus.pending,
            reason=RefundReason.late_payment,
        )
    )
    log_action(session, None, "payment.late_refund_queued", "booking", booking.id, {"payment_id": str(payment.id)})
    await session.commit()
    await enqueue("process_refunds")
    await enqueue(
        "notify_user",
        str(booking.user_id),
        f"Refund queued: {booking.listing.title}",
        f"Your payment arrived after the hold expired and seats were gone. A refund of Rs {payment.amount_npr:,} has been queued.",
    )
    return "failed"


async def mark_payment_failed(session: AsyncSession, payment: Payment, raw: dict[str, Any] | None = None) -> None:
    await session.execute(
        update(Payment)
        .where(Payment.id == payment.id, Payment.status == PaymentStatus.initiated)
        .values(status=PaymentStatus.failed, raw=raw if raw is not None else payment.raw)
    )
    await session.commit()


async def verify_khalti_payment(
    session: AsyncSession, redis: Redis | None, payment: Payment
) -> str:
    """Server-side Khalti lookup. Returns 'confirmed' | 'pending' | 'failed'."""
    s = get_settings()
    if not s.khalti_secret_key:
        return "pending"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{s.khalti_base_url.rstrip('/')}/epayment/lookup/",
                json={"pidx": payment.provider_ref},
                headers={"Authorization": f"key {s.khalti_secret_key}"},
            )
    except httpx.HTTPError as exc:
        log.warning("khalti_lookup_http_error", error=repr(exc), payment_id=str(payment.id))
        return "pending"

    if resp.status_code == 400:
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"status": "Expired"}
        await mark_payment_failed(session, payment, raw=data)
        return "failed"
    if resp.status_code >= 400:
        return "pending"

    data = resp.json()
    k_status = data.get("status")
    if k_status == "Completed":
        if int(data.get("total_amount", -1)) != payment.amount_npr * 100:
            log.error("khalti_amount_mismatch", expected=payment.amount_npr * 100, got=data.get("total_amount"))
            await mark_payment_failed(session, payment, raw=data)
            return "failed"
        return await confirm_payment(session, redis, payment, provider_txn_id=data.get("transaction_id"), raw=data)
    if k_status in ("Expired", "User canceled"):
        await mark_payment_failed(session, payment, raw=data)
        return "failed"
    return "pending"


async def verify_esewa_payment(
    session: AsyncSession, redis: Redis | None, payment: Payment
) -> str:
    """Server-side eSewa status check. Returns 'confirmed' | 'pending' | 'failed'."""
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                s.esewa_status_url,
                params={
                    "product_code": s.esewa_product_code,
                    "total_amount": str(payment.amount_npr),
                    "transaction_uuid": payment.provider_ref,
                },
            )
    except httpx.HTTPError as exc:
        log.warning("esewa_status_http_error", error=repr(exc), payment_id=str(payment.id))
        return "pending"

    if resp.status_code >= 400:
        return "pending"
    data = resp.json()
    e_status = data.get("status")
    if e_status == "COMPLETE":
        if float(data.get("total_amount", -1)) != float(payment.amount_npr) or data.get("transaction_uuid") != payment.provider_ref:
            log.error("esewa_mismatch", payment_id=str(payment.id), data=data)
            await mark_payment_failed(session, payment, raw=data)
            return "failed"
        return await confirm_payment(session, redis, payment, provider_txn_id=data.get("ref_id"), raw=data)
    if e_status in ("CANCELED", "NOT_FOUND"):
        await mark_payment_failed(session, payment, raw=data)
        return "failed"
    return "pending"


def verify_esewa_callback_signature(encoded_data: str) -> dict[str, Any] | None:
    """Decode base64 `data` param from eSewa return and verify HMAC-SHA256 in constant time."""
    s = get_settings()
    try:
        padded = encoded_data + "=" * (-len(encoded_data) % 4)
        payload = json.loads(base64.b64decode(padded.encode()).decode())
        signed_names = [f.strip() for f in str(payload.get("signed_field_names", "")).split(",") if f.strip()]
        msg = ",".join(f"{name}={payload.get(name, '')}" for name in signed_names)
        expected = _esewa_signature(msg, s.esewa_secret_key)
        provided = str(payload.get("signature", ""))
        if not hmac.compare_digest(expected, provided):
            return None
        return payload
    except Exception:
        return None


async def refresh_payment_status(
    session: AsyncSession, redis: Redis | None, user: User, payment_id: uuid.UUID
) -> PaymentRefreshOut:
    payment = await session.scalar(
        select(Payment).options(selectinload(Payment.booking)).where(Payment.id == payment_id)
    )
    if payment is None or payment.booking.user_id != user.id:
        raise not_found("Payment")

    if payment.status == PaymentStatus.initiated:
        if payment.provider == PaymentProvider.khalti:
            await verify_khalti_payment(session, redis, payment)
        elif payment.provider == PaymentProvider.esewa:
            await verify_esewa_payment(session, redis, payment)

    session.expire_all()
    refreshed_payment = await session.get(Payment, payment_id)
    booking = await load_booking_full(session, payment.booking_id)
    assert refreshed_payment is not None and booking is not None
    return PaymentRefreshOut(status=refreshed_payment.status, booking=build_booking_out(booking))


async def complete_mock_payment(
    session: AsyncSession, redis: Redis | None, user: User, payment_id: uuid.UUID, outcome: str
) -> PaymentRefreshOut:
    s = get_settings()
    if s.payments_mode != "mock" or s.environment == "production":
        raise not_found("Payment")

    payment = await session.scalar(
        select(Payment).options(selectinload(Payment.booking)).where(Payment.id == payment_id)
    )
    if payment is None or payment.booking.user_id != user.id:
        raise not_found("Payment")
    if payment.provider != PaymentProvider.mock:
        raise bad_request("not_mock_payment", "Only mock payments can be completed with this endpoint.")

    if payment.status == PaymentStatus.initiated:
        if outcome == "success":
            await confirm_payment(
                session, redis, payment, provider_txn_id=f"mock-txn-{uuid.uuid4().hex[:8]}", raw={"mock": "success"}
            )
        else:
            await mark_payment_failed(session, payment, raw={"mock": "failure"})

    session.expire_all()
    refreshed = await session.get(Payment, payment_id)
    booking = await load_booking_full(session, payment.booking_id)
    assert refreshed is not None and booking is not None
    return PaymentRefreshOut(status=refreshed.status, booking=build_booking_out(booking))


async def send_khalti_refund(payment: Payment, refund: Refund) -> tuple[bool, str | None]:
    """Call Khalti Refund API when configured. Returns (ok, provider_ref)."""
    s = get_settings()
    if s.payments_mode == "mock" and payment.provider == PaymentProvider.mock:
        return True, f"mock-refund-{refund.id.hex[:8]}"
    if payment.provider != PaymentProvider.khalti or not s.khalti_secret_key or not payment.provider_txn_id:
        return False, None

    parsed = urlparse(s.khalti_base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    url = f"{origin}/api/merchant-transaction/{payment.provider_txn_id}/refund/"
    body = {"amount": refund.amount_npr * 100} if refund.amount_npr < payment.amount_npr else None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=body, headers={"Authorization": f"key {s.khalti_secret_key}"})
        if resp.status_code < 400:
            return True, payment.provider_txn_id
        log.warning("khalti_refund_failed", status=resp.status_code, body=resp.text[:300], refund_id=str(refund.id))
    except httpx.HTTPError as exc:
        log.warning("khalti_refund_http_error", error=repr(exc), refund_id=str(refund.id))
    return False, None
