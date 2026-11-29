"""Host permission and QR check-in tests before exposing host routes."""

import asyncio

import pytest

from app.models import HostRole
from app.security import derive_ticket_token


@pytest.mark.asyncio
async def test_scan_reuse_wrong_event_and_permissions(client, mk, auth):
    owner = await mk.user()
    outsider = await mk.user()
    host = await mk.host(owner)
    first = await mk.listing(host, title="First", starts_in_hours=0)
    second = await mk.listing(host, title="Second", starts_in_hours=0)
    booking = await mk.booking(first)
    ticket = booking.tickets[0]
    token = derive_ticket_token(ticket.id, ticket.token_nonce)
    async def scan(user, listing):
        return await client.post("/api/v1/host/scan", headers=auth(user), json={"listing_id": str(listing.id), "token": token})
    denied = await scan(outsider, first)
    assert denied.status_code in (403, 404)
    wrong = await scan(owner, second)
    assert wrong.status_code == 200 and wrong.json()["result"] == "wrong_event"
    valid = await scan(owner, first)
    assert valid.status_code == 200 and valid.json()["result"] == "valid", valid.text
    used = await scan(owner, first)
    assert used.status_code == 200 and used.json()["result"] == "already_used", used.text


@pytest.mark.asyncio
async def test_host_create_and_draft_permissions(client, mk, auth):
    owner, outsider = await mk.user(), await mk.user()
    created = await client.post("/api/v1/hosts", headers=auth(owner), json={"name": "Test host", "type": "organizer"})
    assert created.status_code == 201, created.text
    host_id = created.json()["id"]
    forbidden = await client.get(f"/api/v1/hosts/{host_id}", headers=auth(outsider))
    assert forbidden.status_code in (403, 404)
    draft = await client.post(f"/api/v1/hosts/{host_id}/listings", headers=auth(owner), json={"category": "events"})
    assert draft.status_code == 201, draft.text
    assert draft.json()["status"] == "draft"
    draft_id = draft.json()["id"]
    update = await client.patch(f"/api/v1/host/listings/{draft_id}", headers=auth(owner), json={"title": "A neighbourhood meetup"})
    assert update.status_code == 200 and update.json()["title"] == "A neighbourhood meetup", update.text
    dashboard = await client.get(f"/api/v1/hosts/{host_id}/dashboard", headers=auth(owner))
    assert dashboard.status_code == 200, dashboard.text
    listing_page = await client.get(f"/api/v1/hosts/{host_id}/listings", headers=auth(owner))
    assert listing_page.status_code == 200 and listing_page.json()["items"][0]["id"] == draft_id


@pytest.mark.asyncio
async def test_delete_protects_future_bookings_and_staff_cannot_edit(client, mk, auth):
    owner, staff = await mk.user(), await mk.user()
    host = await mk.host(owner)
    await mk.member(host, staff, role=HostRole.staff)
    listing = await mk.listing(host)
    await mk.booking(listing)
    denied = await client.patch(f"/api/v1/host/listings/{listing.id}", headers=auth(staff), json={"title": "Changed"})
    assert denied.status_code in (403, 404)
    for path in (f"/api/v1/hosts/{host.id}", f"/api/v1/hosts/{host.id}/listings", f"/api/v1/hosts/{host.id}/dashboard"):
        response = await client.get(path, headers=auth(staff))
        assert response.status_code in (403, 404), (path, response.text)
    scan_choices = await client.get(f"/api/v1/hosts/{host.id}/scan-listings", headers=auth(staff))
    assert scan_choices.status_code == 200, scan_choices.text
    assert scan_choices.json()["items"] == [{"id": str(listing.id), "title": listing.title, "category": "events"}]
    response = await client.delete(f"/api/v1/host/listings/{listing.id}", headers=auth(owner))
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "future_bookings"


@pytest.mark.asyncio
async def test_staff_manual_checkin_and_lookup(client, mk, auth):
    owner, staff, outsider = await mk.user(), await mk.user(), await mk.user()
    host = await mk.host(owner)
    await mk.member(host, staff, role=HostRole.staff)
    listing = await mk.listing(host, starts_in_hours=0)
    booking = await mk.booking(listing)
    ticket_id = booking.tickets[0].id
    endpoint = f"/api/v1/host/listings/{listing.id}/checkin"
    assert (await client.get(endpoint, headers=auth(outsider))).status_code in (403, 404)
    state = await client.get(endpoint, headers=auth(staff))
    assert state.status_code == 200, state.text
    assert any(row["ticket_id"] == str(ticket_id) for row in state.json()["attendees"])
    checked = await client.post(f"/api/v1/host/tickets/{ticket_id}/check-in", headers=auth(staff))
    assert checked.status_code == 200 and checked.json()["result"] == "valid", checked.text
    again = await client.post(f"/api/v1/host/tickets/{ticket_id}/check-in", headers=auth(staff))
    assert again.status_code == 200 and again.json()["result"] == "already_used", again.text
    updated = await client.get(endpoint, headers=auth(staff))
    assert updated.json()["counters"]["checked_in"] == 1


@pytest.mark.asyncio
@pytest.mark.concurrent
async def test_simultaneous_scans_admit_ticket_once(client, mk, auth):
    owner = await mk.user()
    host = await mk.host(owner)
    listing = await mk.listing(host, starts_in_hours=0)
    booking = await mk.booking(listing)
    ticket = booking.tickets[0]
    token = derive_ticket_token(ticket.id, ticket.token_nonce)
    body = {"listing_id": str(listing.id), "token": token}
    responses = await asyncio.gather(*[
        client.post("/api/v1/host/scan", headers=auth(owner), json=body) for _ in range(2)
    ])
    assert all(response.status_code == 200 for response in responses), [r.text for r in responses]
    assert sorted(response.json()["result"] for response in responses) == ["already_used", "valid"]
