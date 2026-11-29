import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user
from app.models import User
from app.ratelimit import rate_limit
from app.redis import get_redis
from app.schemas.account import IdentifierVerify, ProfilePatch
from app.schemas.auth import Me, OtpRequest, OtpSent
from app.schemas.bookings import BookingPage, SavedIdsOut
from app.schemas.listings import ListingCard
from app.services import accounts
from app.services import bookings as bookings_service
from pydantic import BaseModel

router = APIRouter(prefix="/me", tags=["account"])


class SavedPage(BaseModel):
    items: list[ListingCard]
    next_cursor: str | None = None


@router.patch("", response_model=Me)
async def update_me(body: ProfilePatch, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Change name, saved location (inside Nepal) or notification settings. Fields you leave out stay as they are."""
    await accounts.update_profile(session, user, body)
    await session.commit()
    return await accounts.build_me(session, user)


@router.post("/identifiers/request", response_model=OtpSent, dependencies=[Depends(rate_limit("me_identifier_request", 10, 600))])
async def request_identifier(
    body: OtpRequest,
    user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
    session: AsyncSession = Depends(get_session),
):
    """Send a code to the phone or email you want to add. 409 when you already have one or it belongs to someone else."""
    return OtpSent(expires_in=await accounts.request_identifier(redis, session, user, body.channel, body.identifier))


@router.post("/identifiers/verify", response_model=Me, dependencies=[Depends(rate_limit("me_identifier_verify", 20, 600))])
async def verify_identifier(
    body: IdentifierVerify,
    user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
    session: AsyncSession = Depends(get_session),
):
    """Check the code and add the phone or email to the account."""
    await accounts.add_identifier(redis, session, user, body.channel, body.identifier, body.code)
    await session.commit()
    return await accounts.build_me(session, user)


@router.delete("", status_code=204)
async def delete_me(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    """Delete the account: name, phone and email are removed, tickets and money records stay.

    409 `has_upcoming_bookings` or `owns_hosts` explain what to sort out first.
    """
    await accounts.delete_account(session, user)
    await session.commit()
    return Response(status_code=204)


@router.get("/saved", response_model=SavedPage)
async def get_saved(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await accounts.list_saved(session, user, limit=limit, cursor=cursor)


@router.get("/saved/ids", response_model=SavedIdsOut)
async def get_saved_ids(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    return SavedIdsOut(ids=await accounts.list_saved_ids(session, user))


@router.put("/saved/{listing_id}", status_code=204)
async def put_saved(listing_id: uuid.UUID, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await accounts.save_listing(session, user, listing_id)
    await session.commit()
    return Response(status_code=204)


@router.delete("/saved/{listing_id}", status_code=204)
async def delete_saved(listing_id: uuid.UUID, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await accounts.unsave_listing(session, user, listing_id)
    await session.commit()
    return Response(status_code=204)


@router.get("/bookings", response_model=BookingPage)
async def get_my_bookings(
    scope: Literal["upcoming", "past", "all"] = "upcoming",
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await bookings_service.list_user_bookings(session, user, scope=scope, limit=limit, cursor=cursor)
