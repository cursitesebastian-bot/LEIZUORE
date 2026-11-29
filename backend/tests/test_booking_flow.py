"""Booking tests using real API endpoints and database fixtures."""

import asyncio

import pytest


@pytest.mark.asyncio
async def test_free_booking_is_idempotent_and_does_not_oversell(client, mk, auth):
    host = await mk.host()
    listing = await mk.listing(host, tickets=[("General", 0, 1)])
    buyer = await mk.user()
    other = await mk.user()
    body = {"listing_id": str(listing.id), "slot_id": str(listing.slots[0].id), "items": [{"ticket_type_id": str(listing.ticket_types[0].id), "quantity": 1}]}
    headers = {**auth(buyer), "Idempotency-Key": "first-booking-key"}
    response = await client.post("/api/v1/bookings", json=body, headers=headers)
    assert response.status_code == 201, response.text
    booking = response.json()
    assert booking["status"] == "confirmed"
    assert len(booking["tickets"]) == 1 and booking["tickets"][0]["qr_token"]
    replay = await client.post("/api/v1/bookings", json=body, headers=headers)
    assert replay.status_code == 201 and replay.json()["id"] == booking["id"]
    sold_out = await client.post("/api/v1/bookings", json=body, headers={**auth(other), "Idempotency-Key": "other-booking-key"})
    assert sold_out.status_code == 409, sold_out.text
    assert sold_out.json()["error"]["code"] == "sold_out"
    private = await client.get(f"/api/v1/bookings/{booking['id']}", headers=auth(other))
    assert private.status_code == 404


@pytest.mark.asyncio
@pytest.mark.concurrent
async def test_two_buyers_compete_for_last_ticket(client, mk, auth):
    host = await mk.host()
    listing = await mk.listing(host, tickets=[("General", 0, 1)])
    buyers = [await mk.user(), await mk.user()]
    body = {"listing_id": str(listing.id), "slot_id": str(listing.slots[0].id), "items": [{"ticket_type_id": str(listing.ticket_types[0].id), "quantity": 1}]}
    responses = await asyncio.gather(*[
        client.post("/api/v1/bookings", json=body, headers={**auth(buyer), "Idempotency-Key": f"parallel-buyer-{i}"})
        for i, buyer in enumerate(buyers)
    ])
    assert sorted(r.status_code for r in responses) == [201, 409], [r.text for r in responses]
