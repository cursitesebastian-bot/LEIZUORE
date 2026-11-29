import math
import re

import pytest

from app import utils
from app.models import Host, Listing
from app.utils import (
    RESERVED_HOST_SLUGS,
    bounding_box,
    haversine_km,
    slugify,
    unique_slug,
    unique_suffix,
)


# ------------------------------------------------------------ slugs
@pytest.mark.parametrize(
    "text, expected",
    [
        ("Himalayan Run Club", "himalayan-run-club"),
        ("  --Café   Zoure!! ", "cafe-zoure"),
        ("Momo & Chiya (Thamel)", "momo-chiya-thamel"),
        ("ALREADY-slugged_text", "already-slugged-text"),
    ],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_slugify_falls_back_when_nothing_latin_is_left():
    assert slugify("हिमालयन रन क्लब") == "item"
    assert slugify("!!!", fallback="host") == "host"
    assert slugify("", fallback="listing") == "listing"


def test_slugify_truncates_without_leaving_a_trailing_hyphen():
    slug = slugify("word " * 30, max_length=10)  # 'word-word-' cut at the hyphen
    assert slug == "word-word"


def test_unique_suffix_is_lowercase_hex_of_the_requested_length():
    for length in (1, 3, 4, 8, 12):
        suffix = unique_suffix(length)
        assert len(suffix) == length and re.fullmatch(r"[0-9a-f]+", suffix)


def test_reserved_host_slugs_are_the_words_of_the_static_host_routes():
    assert {"onboarding", "dashboard", "listings", "scan", "archive", "team", "payouts", "settings", "venue", "new", "login", "admin", "api"} == RESERVED_HOST_SLUGS


async def test_unique_slug_uses_the_plain_slug_when_it_is_free(db):
    assert await unique_slug(db, Host.slug, "Himalayan Run Club") == "himalayan-run-club"


async def test_unique_slug_adds_a_short_suffix_when_the_slug_is_taken(db, mk):
    await mk.host(slug="himalayan-run-club")
    slug = await unique_slug(db, Host.slug, "Himalayan Run Club")
    assert re.fullmatch(r"himalayan-run-club-[0-9a-f]{4}", slug)


@pytest.mark.parametrize("word", sorted(RESERVED_HOST_SLUGS))
async def test_unique_slug_never_returns_a_reserved_word(db, word):
    slug = await unique_slug(db, Host.slug, word.title(), reserved=RESERVED_HOST_SLUGS, fallback="host")
    assert slug != word and slug.startswith(f"{word}-")


async def test_unique_slug_can_always_add_a_suffix_for_listings(db):
    slug = await unique_slug(db, Listing.slug, "Friday Night Run", always_suffix=True, max_length=60)
    assert re.fullmatch(r"friday-night-run-[0-9a-f]{4}", slug)


async def test_unique_slug_keeps_trying_until_it_finds_a_free_one(db, mk, monkeypatch):
    for taken in ("club", "club-aaaa", "club-bbbb"):
        await mk.host(slug=taken)
    suffixes = iter(["aaaa", "bbbb", "cccc"])
    monkeypatch.setattr(utils, "unique_suffix", lambda length=4: next(suffixes))
    assert await unique_slug(db, Host.slug, "Club") == "club-cccc"


# ------------------------------------------------------------ geo
def test_haversine_distances():
    assert haversine_km(27.7, 85.3, 27.7, 85.3) == 0
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.195, abs=0.01)  # one degree of latitude
    assert haversine_km(27.7172, 85.3240, 28.2096, 83.9856) == pytest.approx(143, abs=3)  # Kathmandu to Pokhara
    assert haversine_km(27.6396, 85.3597, 27.6726, 85.3142) == haversine_km(27.6726, 85.3142, 27.6396, 85.3597)


def test_bounding_box_contains_the_whole_radius_circle():
    lat, lng, radius = 27.7, 85.3, 30
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius)
    assert haversine_km(lat, lng, max_lat, lng) == pytest.approx(radius, abs=0.05)
    assert haversine_km(lat, lng, min_lat, lng) == pytest.approx(radius, abs=0.05)
    assert haversine_km(lat, lng, lat, max_lng) >= radius - 0.05
    assert haversine_km(lat, lng, lat, min_lng) >= radius - 0.05
    for bearing in range(0, 360, 15):  # every point of the circle is inside the box
        dlat = math.degrees(radius / utils.EARTH_RADIUS_KM) * math.cos(math.radians(bearing))
        dlng = math.degrees(radius / utils.EARTH_RADIUS_KM) * math.sin(math.radians(bearing)) / math.cos(math.radians(lat))
        assert min_lat <= lat + dlat <= max_lat and min_lng <= lng + dlng <= max_lng
