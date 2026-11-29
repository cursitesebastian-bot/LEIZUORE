"""Reusable auth and permission dependencies. Use these; do not re-implement permission checks in routers.

    user  = Depends(get_current_user)    any signed-in, active user (401 without a valid token, 403 if disabled)
    user  = Depends(get_optional_user)   the same, or None when no token was sent (a bad token is still a 401)
    admin = Depends(require_admin)       site admin (UserRole.admin). Admins are NOT automatically hosts.

    # Host-level routes (path parameter {host_id}). Returns HostAccess(user, host, member_role).
    access = Depends(require_host_role())                    # owners only
    access = Depends(require_host_role(HostRole.staff))      # owners and staff ("staff ok" routes)

    # Listing-level routes (path parameter {listing_id}, or {id} with param="id").
    # Returns ListingAccess(user, host, member_role, listing): the host is derived from the listing.
    access = Depends(require_listing_role())                         # /x/{listing_id}, owners only
    access = Depends(require_listing_role(HostRole.staff, param="id"))   # /host/listings/{id}, staff ok

    # When the id is not a path parameter (POST /host/scan has it in the body, tickets belong to a listing):
    access = await resolve_listing_access(session, user, listing_id, HostRole.staff)

Rules
- Owners may do everything; staff only where the route lists HostRole.staff.
- Not a member of the host, or the host/listing does not exist, or the listing is deleted: 404, so ids cannot
  be probed. A member whose role is not allowed: 403.
- Roles and is_active are read from the database on every request (not from the JWT), so a demotion or ban
  takes effect immediately. A deleted account is a 401 (the session no longer exists).
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.errors import AppError, forbidden, not_found, unauthorized
from app.models import Host, HostMember, HostRole, Listing, ListingStatus, User, UserRole
from app.security import decode_token

bearer = HTTPBearer(auto_error=False, description="Access token from /auth/otp/verify")


@dataclass(frozen=True, slots=True)
class HostAccess:
    user: User
    host: Host
    member_role: HostRole


@dataclass(frozen=True, slots=True)
class ListingAccess(HostAccess):
    listing: Listing


# ----------------------------------------------------------------- users
async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User:
    if creds is None:
        raise unauthorized()
    claims = decode_token(creds.credentials, "access")
    user = await session.get(User, uuid.UUID(claims["sub"]))
    if user is None or user.deleted_at is not None:
        raise unauthorized("Your session is not valid. Please sign in again.")
    if not user.is_active:
        raise AppError(403, "account_disabled", "This account has been disabled.")
    return user


async def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
) -> User | None:
    return await get_current_user(creds, session) if creds else None


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.admin:
        raise forbidden()
    return user


# ----------------------------------------------------------------- hosts and listings
def _allowed(roles: tuple[HostRole, ...]) -> frozenset[HostRole]:
    return frozenset({HostRole.owner, *(HostRole(r) for r in roles)})


async def resolve_host_access(
    session: AsyncSession, user: User, host_id: uuid.UUID, *roles: HostRole
) -> HostAccess:
    row = (
        await session.execute(
            select(Host, HostMember.role)
            .join(HostMember, HostMember.host_id == Host.id)
            .where(Host.id == host_id, HostMember.user_id == user.id)
        )
    ).first()
    if row is None:
        raise not_found("Host")
    host, member_role = row
    if member_role not in _allowed(roles):
        raise forbidden("You don't have permission to do that for this host.")
    return HostAccess(user=user, host=host, member_role=member_role)


async def resolve_listing_access(
    session: AsyncSession, user: User, listing_id: uuid.UUID, *roles: HostRole
) -> ListingAccess:
    row = (
        await session.execute(
            select(Listing, Host, HostMember.role)
            .join(Host, Host.id == Listing.host_id)
            .join(HostMember, (HostMember.host_id == Host.id) & (HostMember.user_id == user.id))
            .where(Listing.id == listing_id, Listing.status != ListingStatus.deleted)
        )
    ).first()
    if row is None:
        raise not_found("Listing")
    listing, host, member_role = row
    if member_role not in _allowed(roles):
        raise forbidden("You don't have permission to do that for this listing.")
    return ListingAccess(user=user, host=host, member_role=member_role, listing=listing)


def require_host_role(*roles: HostRole):
    """Dependency for routes with a {host_id} path parameter. Owners always pass; list HostRole.staff to let staff in."""

    async def dependency(
        host_id: uuid.UUID,
        user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> HostAccess:
        return await resolve_host_access(session, user, host_id, *roles)

    return dependency


def require_listing_role(*roles: HostRole, param: Literal["listing_id", "id"] = "listing_id"):
    """Dependency for routes with a {listing_id} (default) or {id} (param="id") path parameter."""

    if param == "id":

        async def by_id(
            id: uuid.UUID,
            user: User = Depends(get_current_user),
            session: AsyncSession = Depends(get_session),
        ) -> ListingAccess:
            return await resolve_listing_access(session, user, id, *roles)

        return by_id

    async def by_listing_id(
        listing_id: uuid.UUID,
        user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> ListingAccess:
        return await resolve_listing_access(session, user, listing_id, *roles)

    return by_listing_id
