from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import (
    HostAccess,
    ListingAccess,
    get_current_user,
    require_host_role,
    require_listing_role,
    resolve_listing_access,
)
from app.models import BookingStatus, HostRole, Listing, ListingStatus, User
from app.ratelimit import rate_limit_user
from app.redis import get_redis
from app.schemas.hosts import (
    AnnounceIn,
    AnnounceOut,
    CancelListingIn,
    CheckinOut,
    HostBookingsOut,
    HostCreateIn,
    HostDashboardOut,
    HostListingCreateIn,
    HostListingOut,
    HostListingPage,
    HostListingPatchIn,
    HostPatchIn,
    HostPayoutsOut,
    HostPrivateOut,
    HostVerificationIn,
    PayoutCreateIn,
    PayoutRequestOut,
    PublishOut,
    ScanIn,
    ScanListingChoicePage,
    ScanResultOut,
    TeamAddIn,
    TeamMemberOut,
)
from app.services import hosts as hosts_service

hosts_router = APIRouter(prefix="/hosts", tags=["host"])
host_listing_router = APIRouter(prefix="/host", tags=["host"])


# ---- Host level (/hosts)
@hosts_router.post("", response_model=HostPrivateOut, status_code=201)
async def create_host(
    body: HostCreateIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.create_host(session, user, body)


@hosts_router.get("/{host_id}", response_model=HostPrivateOut)
async def get_host(access: HostAccess = Depends(require_host_role())):
    return hosts_service.build_host_private(access.host, access.member_role)


@hosts_router.patch("/{host_id}", response_model=HostPrivateOut)
async def update_host(
    body: HostPatchIn,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.update_host(session, access, body)


@hosts_router.post("/{host_id}/verification", response_model=HostPrivateOut)
async def submit_verification(
    body: HostVerificationIn,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.submit_verification(session, access, body)


@hosts_router.get("/{host_id}/dashboard", response_model=HostDashboardOut)
async def dashboard(
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.get_dashboard(session, access)


@hosts_router.get("/{host_id}/listings", response_model=HostListingPage)
async def list_host_listings(
    status: ListingStatus | None = None,
    q: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.list_host_listings(session, access, status=status, q=q, limit=limit, cursor=cursor)


@hosts_router.get("/{host_id}/scan-listings", response_model=ScanListingChoicePage)
async def scan_listings(
    limit: int = Query(default=50, ge=1, le=50),
    cursor: str | None = None,
    access: HostAccess = Depends(require_host_role(HostRole.staff)),
    session: AsyncSession = Depends(get_session),
):
    # Staff need event identity to select a scanner, not revenue or host finances.
    from sqlalchemy import select
    from app.services.listings import decode_cursor, encode_cursor

    offset = decode_cursor(cursor)
    rows = list((await session.scalars(
        select(Listing).where(
            Listing.host_id == access.host.id,
            Listing.status.in_([ListingStatus.published, ListingStatus.paused, ListingStatus.ended, ListingStatus.cancelled]),
        )
        .order_by(Listing.updated_at.desc(), Listing.id).offset(offset).limit(limit + 1)
    )).all())
    return ScanListingChoicePage(
        items=[{"id": row.id, "title": row.title, "category": row.category} for row in rows[:limit]],
        next_cursor=encode_cursor(offset + limit) if len(rows) > limit else None,
    )


@hosts_router.post("/{host_id}/listings", response_model=HostListingOut, status_code=201)
async def create_listing(
    body: HostListingCreateIn,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.create_listing_draft(session, access, body)


@hosts_router.get("/{host_id}/archive", response_model=HostListingPage)
async def archive(
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.list_host_listings(session, access, limit=limit, cursor=cursor, archive_only=True)


@hosts_router.get("/{host_id}/team", response_model=list[TeamMemberOut])
async def get_team(
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.list_team(session, access)


@hosts_router.post("/{host_id}/team", response_model=TeamMemberOut, status_code=201)
async def add_team_member(
    body: TeamAddIn,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.add_team_member(session, access, body)


@hosts_router.delete("/{host_id}/team/{member_id}", status_code=204)
async def remove_team_member(
    member_id: uuid.UUID,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    await hosts_service.remove_team_member(session, access, member_id)
    return Response(status_code=204)


@hosts_router.get("/{host_id}/payouts", response_model=HostPayoutsOut)
async def get_payouts(
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.get_payouts(session, access)


@hosts_router.post("/{host_id}/payouts", response_model=PayoutRequestOut, status_code=201)
async def request_payout(
    body: PayoutCreateIn,
    access: HostAccess = Depends(require_host_role()),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.request_payout(session, access, body)


# ---- Listing level (/host)
@host_listing_router.get("/listings/{id}", response_model=HostListingOut)
async def get_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    full = await hosts_service.load_host_listing_full(session, access.listing.id)
    assert full is not None
    return await hosts_service.build_host_listing_out(session, full, access.member_role)


@host_listing_router.patch("/listings/{id}", response_model=HostListingOut)
async def patch_listing(
    body: HostListingPatchIn,
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await hosts_service.update_listing(session, redis, access, body)


@host_listing_router.post("/listings/{id}/publish", response_model=PublishOut)
async def publish_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await hosts_service.publish_listing(session, redis, access)


@host_listing_router.post("/listings/{id}/pause", response_model=HostListingOut)
async def pause_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await hosts_service.pause_or_resume_listing(session, redis, access, target=ListingStatus.paused)


@host_listing_router.post("/listings/{id}/resume", response_model=HostListingOut)
async def resume_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await hosts_service.pause_or_resume_listing(session, redis, access, target=ListingStatus.published)


@host_listing_router.post("/listings/{id}/duplicate", response_model=HostListingOut, status_code=201)
async def duplicate_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.duplicate_listing(session, access)


@host_listing_router.post("/listings/{id}/cancel", response_model=HostListingOut)
async def cancel_listing(
    body: CancelListingIn = CancelListingIn(),
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    return await hosts_service.cancel_listing(session, redis, access, body)


@host_listing_router.delete("/listings/{id}", status_code=204)
async def delete_listing(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
):
    await hosts_service.delete_listing(session, redis, access)
    return Response(status_code=204)


@host_listing_router.get("/listings/{id}/bookings", response_model=HostBookingsOut)
async def list_listing_bookings(
    q: str | None = None,
    status: BookingStatus | None = None,
    slot_id: uuid.UUID | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.list_listing_bookings(session, access, q=q, status=status, slot_id=slot_id, limit=limit, cursor=cursor)


@host_listing_router.get("/listings/{id}/bookings.csv")
async def export_listing_bookings_csv(
    q: str | None = None,
    status: BookingStatus | None = None,
    slot_id: uuid.UUID | None = None,
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    csv_bytes = await hosts_service.export_bookings_csv(session, access, q=q, status=status, slot_id=slot_id)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="bookings-{access.listing.slug}.csv"'},
    )


@host_listing_router.post(
    "/listings/{id}/announce",
    response_model=AnnounceOut,
    dependencies=[Depends(rate_limit_user("announce", 3, 86400))],
)
async def announce(
    body: AnnounceIn,
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.announce_to_attendees(session, access, body)


@host_listing_router.get("/listings/{id}/checkin", response_model=CheckinOut)
async def checkin_state(
    slot_id: uuid.UUID | None = None,
    q: str | None = None,
    access: ListingAccess = Depends(require_listing_role(HostRole.staff, param="id")),
    session: AsyncSession = Depends(get_session),
):
    return await hosts_service.get_checkin_state(session, access, slot_id=slot_id, q=q)


@host_listing_router.post("/scan", response_model=ScanResultOut, dependencies=[Depends(rate_limit_user("scan", 120, 60))])
async def scan_qr(
    body: ScanIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    access = await resolve_listing_access(session, user, body.listing_id, HostRole.staff)
    return await hosts_service.scan_ticket(session, access, body.token)


@host_listing_router.post(
    "/tickets/{ticket_id}/check-in",
    response_model=ScanResultOut,
    dependencies=[Depends(rate_limit_user("scan", 120, 60))],
)
async def manual_checkin(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from sqlalchemy import select
    from app.errors import not_found
    from app.models import Ticket

    listing_id = await session.scalar(select(Ticket.listing_id).where(Ticket.id == ticket_id))
    if listing_id is None:
        raise not_found("Ticket")
    access = await resolve_listing_access(session, user, listing_id, HostRole.staff)
    return await hosts_service.manual_checkin_ticket(session, access, ticket_id)
