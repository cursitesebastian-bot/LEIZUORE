from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.deps import get_current_user
from app.models import Payment, PaymentProvider, User
from app.redis import get_redis
from app.routers.bookings import require_idempotency_key
from app.schemas.bookings import MockPaymentCompleteIn, PaymentInitiateIn, PaymentInitiationOut, PaymentRefreshOut
from app.services.payments import service as payments_service

router = APIRouter(prefix="/payments", tags=["payments"])


def _result_redirect(booking_id: uuid.UUID | str, status: str) -> RedirectResponse:
    base = get_settings().frontend_origin
    return RedirectResponse(url=f"{base}/checkout/{booking_id}/result?status={status}", status_code=302)


@router.post("/initiate", response_model=PaymentInitiationOut)
async def initiate_payment(
    body: PaymentInitiateIn,
    idempotency_key: str = Depends(require_idempotency_key),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await payments_service.initiate_payment(session, user, body, idempotency_key)


@router.get("/khalti/return")
async def khalti_return(
    pidx: str | None = None,
    purchase_order_id: str | None = None,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    if not pidx:
        return RedirectResponse(url=f"{get_settings().frontend_origin}/account/tickets", status_code=302)
    payment = await session.scalar(
        select(Payment).where(Payment.provider == PaymentProvider.khalti, Payment.provider_ref == pidx)
    )
    if payment is None:
        target = purchase_order_id or "unknown"
        return _result_redirect(target, "failed")
    status = await payments_service.verify_khalti_payment(session, redis, payment)
    return _result_redirect(payment.booking_id, status)


@router.get("/esewa/success")
async def esewa_success(
    data: str | None = None,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    if not data:
        return RedirectResponse(url=f"{get_settings().frontend_origin}/account/tickets", status_code=302)
    payload = payments_service.verify_esewa_callback_signature(data)
    if payload is None:
        return RedirectResponse(url=f"{get_settings().frontend_origin}/account/tickets", status_code=302)
    tx_uuid = str(payload.get("transaction_uuid", ""))
    payment = await session.scalar(
        select(Payment).where(Payment.provider == PaymentProvider.esewa, Payment.provider_ref == tx_uuid)
    )
    if payment is None:
        return RedirectResponse(url=f"{get_settings().frontend_origin}/account/tickets", status_code=302)
    status = await payments_service.verify_esewa_payment(session, redis, payment)
    return _result_redirect(payment.booking_id, status)


@router.get("/esewa/failure")
async def esewa_failure(
    transaction_uuid: str | None = Query(default=None),
    data: str | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
):
    tx_uuid = transaction_uuid
    if not tx_uuid and data:
        payload = payments_service.verify_esewa_callback_signature(data)
        if payload:
            tx_uuid = str(payload.get("transaction_uuid", ""))
    if tx_uuid:
        payment = await session.scalar(
            select(Payment).where(Payment.provider == PaymentProvider.esewa, Payment.provider_ref == tx_uuid)
        )
        if payment is not None:
            await payments_service.mark_payment_failed(session, payment)
            return _result_redirect(payment.booking_id, "failed")
    return RedirectResponse(url=f"{get_settings().frontend_origin}/account/tickets", status_code=302)


@router.post("/{payment_id}/refresh", response_model=PaymentRefreshOut)
async def refresh_payment(
    payment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await payments_service.refresh_payment_status(session, redis, user, payment_id)


@router.post("/mock/{payment_id}/complete", response_model=PaymentRefreshOut)
async def complete_mock_payment(
    payment_id: uuid.UUID,
    body: MockPaymentCompleteIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await payments_service.complete_mock_payment(session, redis, user, payment_id, body.outcome)
