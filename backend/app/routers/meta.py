from fastapi import APIRouter, Depends

from app.ratelimit import rate_limit
from app.schemas.listings import AreaOut
from app.services.areas import AREAS
from app.services.listing_schema import get_listing_schema

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/listing-schema", dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def listing_schema() -> dict:
    """Categories, subtypes, allowed kinds, field specs and filter specs."""
    return get_listing_schema()


@router.get("/areas", response_model=list[AreaOut], dependencies=[Depends(rate_limit("public_reads", 120, 60))])
async def areas() -> list[dict]:
    """Known Kathmandu Valley areas with coordinates for the location picker."""
    return AREAS
