from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user
from app.errors import AppError
from app.models import User
from app.ratelimit import rate_limit_user
from app.redis import get_redis
from app.schemas.bookings import BookingCreateIn, BookingOut
from app.services import bookings as bookings_service

router = APIRouter(prefix="/bookings", tags=["bookings"])


def require_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    if not idempotency_key or not (8 <= len(idempotency_key.strip()) <= 80):
        raise AppError(
            422,
            "validation_error",
            "Idempotency-Key header (8-80 characters) is required.",
            [{"field": "Idempotency-Key", "message": "Must be 8-80 characters."}],
        )
    return idempotency_key.strip()


@router.post("", response_model=BookingOut, status_code=201, dependencies=[Depends(rate_limit_user("bookings", 20, 60))])
async def create_booking(
    body: BookingCreateIn,
    idempotency_key: str = Depends(require_idempotency_key),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await bookings_service.create_booking(session, redis, user, body, idempotency_key)


@router.get("/{id}", response_model=BookingOut)
async def get_booking(
    id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await bookings_service.get_user_booking(session, user, id)


@router.post("/{id}/cancel", response_model=BookingOut)
async def cancel_booking(
    id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await bookings_service.cancel_user_booking(session, redis, user, id)
