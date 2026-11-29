from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user
from app.errors import AppError
from app.models import ListingCategory, ListingKind, User
from app.ratelimit import rate_limit
from app.redis import get_redis
from app.schemas.listings import ListingDetail, ListingPage, ListingSlotsOut, PublicHostOut, ReportIn
from app.services import listings as listings_service

router = APIRouter(tags=["discovery"])


@router.get("/listings", response_model=ListingPage, dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def list_listings(
    category: ListingCategory | None = None,
    subtype: str | None = None,
    kind: ListingKind | None = None,
    q: str | None = None,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float = Query(default=30.0, gt=0, le=100),
    include_online: bool = False,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    date: str | None = None,
    free: bool | None = None,
    price_min: int | None = Query(default=None, ge=0),
    price_max: int | None = Query(default=None, ge=0),
    area: str | None = None,
    sort: Literal["trending", "distance", "soonest", "price_asc", "price_desc"] = "trending",
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    difficulty: str | None = None,
    group_size: int | None = Query(default=None, ge=1),
    max_duration: int | None = Query(default=None, ge=1),
    devices: str | None = None,
    age: int | None = Query(default=None, ge=0),
    level: str | None = None,
    time_of_day: Literal["morning", "afternoon", "evening", "night"] | None = None,
    setting: str | None = None,
    access: str | None = None,
    language: str | None = None,
    genre: str | None = None,
    cuisine: str | None = None,
    price_range: str | None = None,
    open_now: bool | None = None,
    table_tonight: bool | None = None,
    has_offers: bool | None = None,
    hourly_max: int | None = Query(default=None, ge=0),
    include: str | None = None,
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    if (lat is None) != (lng is None):
        raise AppError(
            422,
            "validation_error",
            "Send both lat and lng together, or neither.",
            [{"field": "lat" if lat is None else "lng", "message": "Both lat and lng are required together."}],
        )
    if date:
        day = listings_service.parse_date_param(date, "date")
        from datetime import UTC, datetime, time, timedelta
        from app.utils import NPT

        from_dt = datetime.combine(day, time(0, 0), tzinfo=NPT).astimezone(UTC)
        to_dt = datetime.combine(day + timedelta(days=1), time(0, 0), tzinfo=NPT).astimezone(UTC)
    else:
        from_dt = listings_service.parse_dt_param(from_, "from")
        to_dt = listings_service.parse_dt_param(to, "to")

    params = {
        "category": category.value if category else None,
        "subtype": subtype,
        "kind": kind.value if kind else None,
        "q": q,
        "lat": lat,
        "lng": lng,
        "radius_km": radius_km,
        "include_online": include_online,
        "from_dt": from_dt,
        "to_dt": to_dt,
        "free": free,
        "price_min": price_min,
        "price_max": price_max,
        "area": area,
        "sort": sort,
        "limit": limit,
        "cursor": cursor,
        "difficulty": difficulty,
        "group_size": group_size,
        "max_duration": max_duration,
        "devices": devices,
        "age": age,
        "level": level,
        "time_of_day": time_of_day,
        "setting": setting,
        "access": access,
        "language": language,
        "genre": genre,
        "cuisine": cuisine,
        "price_range": price_range,
        "open_now": open_now,
        "table_tonight": table_tonight,
        "has_offers": has_offers,
        "hourly_max": hourly_max,
        "include": include,
    }
    return await listings_service.search_listings(session, redis, params)


@router.get("/listings/{slug}", response_model=ListingDetail, dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def listing_detail(slug: str, session: AsyncSession = Depends(get_session)):
    return await listings_service.get_listing_detail(session, slug)


@router.get("/listings/{slug}/slots", response_model=ListingSlotsOut, dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def listing_slots(
    slug: str,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    from_day = listings_service.parse_date_param(from_, "from")
    to_day = listings_service.parse_date_param(to, "to")
    return await listings_service.get_listing_slots(session, slug, from_day, to_day)


@router.get("/hosts/by-slug/{slug}", response_model=PublicHostOut, dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def public_host(slug: str, session: AsyncSession = Depends(get_session)):
    return await listings_service.get_public_host(session, slug)


@router.post("/listings/{id}/report", status_code=204)
async def report_listing(
    id: uuid.UUID,
    body: ReportIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await listings_service.create_report(session, user, id, body)
    await session.commit()
    return Response(status_code=204)
