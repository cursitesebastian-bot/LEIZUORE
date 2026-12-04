import math
import re
import secrets
import unicodedata
from collections.abc import Collection
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

NPT = ZoneInfo("Asia/Kathmandu")

_NP_MOBILE = re.compile(r"^9[78][0-9]{8}$")

# /host/<slug> is the public host page and static /host/* routes win, so these words can never be host slugs.
RESERVED_HOST_SLUGS = frozenset(
    {"onboarding", "dashboard", "listings", "scan", "archive", "team", "payouts", "settings", "venue", "new", "login", "admin", "api"}
)


def _ascii_digits(text: str) -> str:
    """Devanagari (and other) decimal digits -> 0-9, so '९८४१२३४५६७' works."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in text)


def normalize_phone(raw: str) -> str:
    """Nepali mobile numbers -> E.164 (+97798XXXXXXXX). Raises ValueError otherwise."""
    digits = re.sub(r"[\s\-().]", "", _ascii_digits(raw.strip()))
    for prefix in ("+977", "00977", "977"):
        if digits.startswith(prefix) and len(digits) > len(prefix) + 8:
            digits = digits[len(prefix):]
            break
    digits = digits.removeprefix("0") if len(digits) == 11 else digits
    if not _NP_MOBILE.match(digits):
        raise ValueError("Enter a Nepali mobile number like 98XXXXXXXX")
    return f"+977{digits}"


# --------------------------------------------------------------- slugs
def slugify(text: str, fallback: str = "item", max_length: int = 60) -> str:
    """'Himalayan Run Club!' -> 'himalayan-run-club'. Non-latin text falls back to `fallback`."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_length].strip("-") or fallback


def unique_suffix(length: int = 4) -> str:
    """Random lowercase hex, e.g. '3f9a'."""
    return secrets.token_hex(max(1, math.ceil(length / 2)))[:length]


async def unique_slug(
    session: AsyncSession,
    column: InstrumentedAttribute[str],
    text: str,
    *,
    fallback: str = "item",
    reserved: Collection[str] = (),
    always_suffix: bool = False,
    max_length: int = 60,
) -> str:
    """A slug for `text` that no row has in `column` (e.g. Host.slug).

    The plain slug is used when free ('himalayan-run-club'), otherwise a short random suffix is
    added ('himalayan-run-club-3f9a'). `always_suffix=True` always adds one (listing slugs:
    'friday-night-run-3f9a'). Names in `reserved` are never returned as is.
    The unique constraint stays the final guard: a concurrent insert of the same slug raises
    IntegrityError, so callers creating rows should retry once.
    """
    base = slugify(text, fallback, max_length)
    for attempt in range(8):
        if attempt == 0 and not always_suffix and base not in reserved:
            slug = base
        else:
            slug = f"{base}-{unique_suffix(4 if attempt < 5 else 8)}"
        if await session.scalar(select(column).where(column == slug).limit(1)) is None:
            return slug
    return f"{base}-{unique_suffix(12)}"


# --------------------------------------------------------------- geo
EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bounding_box(lat: float, lng: float, radius_km: float) -> tuple[float, float, float, float]:
    """(min_lat, max_lat, min_lng, max_lng) that fully contains the radius circle."""
    dlat = math.degrees(radius_km / EARTH_RADIUS_KM)
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    dlng = math.degrees(radius_km / (EARTH_RADIUS_KM * cos_lat))
    return lat - dlat, lat + dlat, lng - dlng, lng + dlng
