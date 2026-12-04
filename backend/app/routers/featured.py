"""Development-only simulated featured placements."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.deps import ListingAccess, require_listing_role
from app.errors import AppError
from app.models import FeaturedPlacement, Listing, ListingCategory, ListingKind, ListingStatus, utcnow
from app.services.audit import log_action

router = APIRouter(tags=["featured"])
PRICE_NPR = 1000


def require_mock() -> None:
    settings = get_settings()
    if settings.environment not in ("development", "test") or settings.payments_mode != "mock":
        raise AppError(404, "not_found", "Test featured placement is not available.")


@router.get("/featured/test-placements")
async def featured_listing_ids(session: AsyncSession = Depends(get_session)):
    require_mock()
    rows = (await session.execute(
        select(Listing.id, Listing.slug)
        .select_from(FeaturedPlacement)
        .join(Listing, Listing.id == FeaturedPlacement.listing_id)
        .where(
            Listing.status == ListingStatus.published,
            Listing.category.in_([ListingCategory.events, ListingCategory.shows]),
            Listing.kind == ListingKind.one_time,
            Listing.starts_at > utcnow(),
        )
    )).all()
    return {"items": [{"id": row.id, "slug": row.slug} for row in rows]}


@router.post("/host/listings/{id}/featured/test-payment")
async def test_payment(
    access: ListingAccess = Depends(require_listing_role(param="id")),
    session: AsyncSession = Depends(get_session),
):
    require_mock()
    listing = await session.scalar(select(Listing).where(Listing.id == access.listing.id).with_for_update())
    if not listing or listing.status != ListingStatus.published or listing.kind != ListingKind.one_time or listing.category not in (ListingCategory.events, ListingCategory.shows) or not listing.starts_at or listing.starts_at <= utcnow():
        raise AppError(422, "ineligible", "Only upcoming published events or shows can be featured.")
    existing = await session.scalar(select(FeaturedPlacement).where(FeaturedPlacement.listing_id == listing.id))
    if not existing:
        session.add(FeaturedPlacement(listing_id=listing.id, purchased_by=access.user.id, amount_npr=PRICE_NPR))
        log_action(session, access.user, "featured.test_payment", "listing", listing.id, {"amount_npr": PRICE_NPR})
        await session.commit()
    return {"listing_id": listing.id, "amount_npr": PRICE_NPR, "expires_at": listing.starts_at, "test_payment": True}
