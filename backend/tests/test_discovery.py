"""Public discovery must not expose drafts or expired one-time events."""

import pytest

from app.models import ListingStatus


@pytest.mark.asyncio
async def test_public_list_and_detail_only_show_current_published(client, mk):
    host = await mk.host()
    visible = await mk.listing(host, title="Visible", lat=27.67, lng=85.32)
    draft = await mk.listing(host, title="Draft", status=ListingStatus.draft, lat=27.67, lng=85.32)
    past = await mk.listing(host, title="Past", starts_in_hours=-8, lat=27.67, lng=85.32)
    response = await client.get("/api/v1/listings")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scope"]["mode"] == "all"
    assert {item["slug"] for item in result["items"]} == {visible.slug}
    assert result["items"][0]["distance_km"] is None
    for listing in (draft, past):
        assert (await client.get(f"/api/v1/listings/{listing.slug}")).status_code == 404
    assert (await client.get(f"/api/v1/listings/{visible.slug}")).status_code == 200


@pytest.mark.asyncio
async def test_location_filters_and_metadata(client, mk):
    host = await mk.host()
    near = await mk.listing(host, title="Near", lat=27.67, lng=85.32)
    await mk.listing(host, title="Far", lat=28.21, lng=83.99)
    response = await client.get("/api/v1/listings", params={"lat": 27.67, "lng": 85.32, "radius_km": 5})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["scope"]["mode"] == "nearby"
    assert [item["slug"] for item in result["items"]] == [near.slug]
    assert result["items"][0]["distance_km"] is not None
    assert (await client.get("/api/v1/listings", params={"lat": 27.67})).status_code == 422
    assert (await client.get("/api/v1/meta/listing-schema")).status_code == 200
