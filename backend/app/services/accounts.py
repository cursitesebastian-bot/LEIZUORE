"""Account operations: the Me view, profile edits, adding a phone/email, and deleting the account."""

from redis.asyncio import Redis
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.errors import conflict, not_found
from app.models import (
    Booking,
    BookingStatus,
    Host,
    HostMember,
    HostRole,
    Listing,
    ListingStatus,
    SavedItem,
    Slot,
    User,
    UserRole,
    default_notification_prefs,
    utcnow,
)
from app.schemas.account import ProfilePatch
from app.schemas.auth import Location, Me, MembershipOut, NotificationPrefs
from app.schemas.listings import ListingPage, ListScope
from app.services import auth as auth_service
from app.services.audit import log_action
from app.services.listings import _load_going_counts, _load_upcoming_slots_map, build_listing_card, decode_cursor, encode_cursor
from sqlalchemy.orm import selectinload

_WHAT = {"phone": "phone number", "email": "email address"}


async def build_me(session: AsyncSession, user: User) -> Me:
    rows = (
        await session.execute(
            select(HostMember.role, Host)
            .join(Host, Host.id == HostMember.host_id)
            .where(HostMember.user_id == user.id)
            .order_by(HostMember.created_at, Host.name)
        )
    ).all()
    return Me(
        id=user.id,
        phone=user.phone,
        email=user.email,
        name=user.name,
        role=user.role,
        default_location=Location(**user.default_location) if user.default_location else None,
        notification_prefs=NotificationPrefs(**(user.notification_prefs or {})),
        memberships=[
            MembershipOut(
                host_id=host.id,
                host_name=host.name,
                host_slug=host.slug,
                role=role,
                verification_status=host.verification_status,
                logo_url=host.logo_url,
            )
            for role, host in rows
        ],
    )


async def update_profile(session: AsyncSession, user: User, patch: ProfilePatch) -> None:
    sent = patch.model_fields_set
    if "name" in sent:
        user.name = patch.name
    if "default_location" in sent:
        user.default_location = patch.default_location.model_dump() if patch.default_location else None
    if patch.notification_prefs is not None:
        changes = patch.notification_prefs.model_dump(exclude_none=True)
        user.notification_prefs = {**default_notification_prefs(), **(user.notification_prefs or {}), **changes}
    await session.flush()


async def _check_identifier_available(session: AsyncSession, user: User, channel: str, identifier: str) -> None:
    if getattr(user, channel) is not None:
        raise conflict("identifier_already_set", f"Your account already has a {_WHAT[channel]}.")
    owner = await auth_service.find_user(session, channel, identifier)
    if owner is not None and owner.id != user.id:
        raise conflict("identifier_taken", f"That {_WHAT[channel]} is already used by another account.")


async def request_identifier(redis: Redis, session: AsyncSession, user: User, channel: str, identifier: str) -> int:
    """Send a code to a phone/email the account does not have yet. Returns the code lifetime in seconds."""
    await _check_identifier_available(session, user, channel, identifier)
    return await auth_service.request_otp(redis, channel, identifier, user_id=user.id)


async def add_identifier(
    redis: Redis, session: AsyncSession, user: User, channel: str, identifier: str, code: str
) -> None:
    await _check_identifier_available(session, user, channel, identifier)
    await auth_service.verify_otp(redis, identifier, code, user_id=user.id)
    setattr(user, channel, identifier)
    try:
        await session.flush()
    except IntegrityError:  # claimed by someone else between the check and now
        await session.rollback()
        raise conflict("identifier_taken", f"That {_WHAT[channel]} is already used by another account.") from None


async def delete_account(session: AsyncSession, user: User) -> None:
    """Anonymise the account. Bookings, tickets, payments and the audit log stay (they reference the row).

    Refused while the user has bookings they would still attend, or is the only owner of a host.
    """
    now = utcnow()
    # A pending booking whose hold already ran out is dead, the expiry job just has not flipped it yet.
    upcoming = await session.scalar(
        select(func.count())
        .select_from(Booking)
        .join(Slot, Slot.id == Booking.slot_id)
        .where(
            Booking.user_id == user.id,
            Slot.starts_at > now,
            or_(
                Booking.status == BookingStatus.confirmed,
                and_(Booking.status == BookingStatus.pending, Booking.expires_at > now),
            ),
        )
    )
    if upcoming:
        raise conflict(
            "has_upcoming_bookings",
            "You still have upcoming bookings. Cancel them or wait until they are over, then delete your account.",
            {"count": upcoming},
        )

    other_owner = aliased(HostMember)
    sole_owned = (
        await session.execute(
            select(Host.id, Host.name)
            .join(HostMember, HostMember.host_id == Host.id)
            .where(
                HostMember.user_id == user.id,
                HostMember.role == HostRole.owner,
                ~select(other_owner.id)
                .where(
                    other_owner.host_id == Host.id,
                    other_owner.role == HostRole.owner,
                    other_owner.user_id != user.id,
                )
                .exists(),
            )
            .order_by(Host.name)
        )
    ).all()
    if sole_owned:
        names = ", ".join(f"'{name}'" for _, name in sole_owned)
        raise conflict(
            "owns_hosts",
            f"You are the only owner of {names}. Contact support to close or hand it over before deleting your account.",
            {"hosts": [{"id": str(host_id), "name": name} for host_id, name in sole_owned]},
        )

    await session.execute(delete(HostMember).where(HostMember.user_id == user.id))
    await session.execute(delete(SavedItem).where(SavedItem.user_id == user.id))
    user.name = None
    user.phone = None
    user.email = None
    user.default_location = None
    user.notification_prefs = default_notification_prefs()
    user.role = UserRole.attendee
    user.is_active = False
    user.deleted_at = now
    log_action(session, user, "account.deleted", "user", user.id)
    await session.flush()


async def list_saved(session: AsyncSession, user: User, *, limit: int = 20, cursor: str | None = None) -> dict:
    now = utcnow()
    offset = decode_cursor(cursor)
    rows = list(
        (
            await session.scalars(
                select(Listing)
                .join(SavedItem, SavedItem.listing_id == Listing.id)
                .options(selectinload(Listing.host), selectinload(Listing.ticket_types))
                .where(SavedItem.user_id == user.id, Listing.status == ListingStatus.published)
                .order_by(SavedItem.created_at.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
    )
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    going_map = await _load_going_counts(session, page_rows, now)
    slots_map, inv_map = await _load_upcoming_slots_map(session, [l.id for l in page_rows], now)
    items = [
        build_listing_card(l, going=going_map.get(l.id, 0), slots=slots_map.get(l.id, []), inv_map=inv_map, now=now)
        for l in page_rows
    ]
    return {"items": items, "next_cursor": encode_cursor(offset + limit) if has_more else None}


async def list_saved_ids(session: AsyncSession, user: User) -> list:
    rows = (
        await session.scalars(
            select(SavedItem.listing_id)
            .join(Listing, Listing.id == SavedItem.listing_id)
            .where(SavedItem.user_id == user.id, Listing.status != ListingStatus.deleted)
            .order_by(SavedItem.created_at.desc())
        )
    ).all()
    return list(rows)


async def save_listing(session: AsyncSession, user: User, listing_id) -> None:
    listing = await session.scalar(select(Listing).where(Listing.id == listing_id, Listing.status != ListingStatus.deleted))
    if listing is None:
        raise not_found("Listing")
    existing = await session.scalar(
        select(SavedItem).where(SavedItem.user_id == user.id, SavedItem.listing_id == listing_id)
    )
    if existing is None:
        session.add(SavedItem(user_id=user.id, listing_id=listing_id))
        await session.flush()


async def unsave_listing(session: AsyncSession, user: User, listing_id) -> None:
    await session.execute(delete(SavedItem).where(SavedItem.user_id == user.id, SavedItem.listing_id == listing_id))
