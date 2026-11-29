from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, Booking, BookingStatus, HostMember, HostRole, ListingStatus, SavedItem, User, UserRole, utcnow
from app.services import accounts
from app.services.messaging import console

E164 = "+9779841234567"
KATHMANDU = {"label": "Thamel, Kathmandu", "lat": 27.7152, "lng": 85.3123}


# ------------------------------------------------------------ GET /auth/me
async def test_me_lists_memberships_with_host_details(client, auth, mk):
    user = await mk.user(phone=E164, name="Sita")
    owned = await mk.host(user, name="Himalayan Run Club", verified=True, logo_url="https://example.com/logo.webp")
    other = await mk.host(await mk.user(), name="Patan Yoga")
    await mk.member(other, user, HostRole.staff)

    r = await client.get("/api/v1/auth/me", headers=auth(user))
    assert r.status_code == 200
    me = r.json()
    assert me["id"] == str(user.id) and me["phone"] == E164 and me["email"] is None and me["name"] == "Sita"
    assert me["role"] == "attendee" and me["default_location"] is None
    assert me["notification_prefs"] == {"booking_updates": True, "reminders": True, "marketing": False}
    assert me["memberships"] == [
        {
            "host_id": str(owned.id),
            "host_name": "Himalayan Run Club",
            "host_slug": owned.slug,
            "role": "owner",
            "verification_status": "verified",
            "logo_url": "https://example.com/logo.webp",
        },
        {
            "host_id": str(other.id),
            "host_name": "Patan Yoga",
            "host_slug": other.slug,
            "role": "staff",
            "verification_status": "none",
            "logo_url": None,
        },
    ]


async def test_me_does_not_list_other_peoples_memberships(client, auth, mk):
    user = await mk.user()
    await mk.host(await mk.user())
    assert (await client.get("/api/v1/auth/me", headers=auth(user))).json()["memberships"] == []


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/v1/auth/me"),
        ("PATCH", "/api/v1/me"),
        ("DELETE", "/api/v1/me"),
        ("POST", "/api/v1/me/identifiers/request"),
        ("POST", "/api/v1/me/identifiers/verify"),
    ],
)
async def test_account_routes_need_a_signed_in_user(client, method, path):
    r = await client.request(method, path, json={})
    assert r.status_code == 401


# ------------------------------------------------------------ PATCH /me
async def test_patch_name_is_trimmed(client, auth, mk, db):
    user = await mk.user(name=None)
    r = await client.patch("/api/v1/me", json={"name": "  Sita   Rai "}, headers=auth(user))
    assert r.status_code == 200 and r.json()["name"] == "Sita Rai"
    await db.refresh(user)
    assert user.name == "Sita Rai"


async def test_patch_default_location_and_clearing_it(client, auth, mk, db):
    user = await mk.user()
    r = await client.patch("/api/v1/me", json={"default_location": KATHMANDU}, headers=auth(user))
    assert r.status_code == 200 and r.json()["default_location"] == KATHMANDU
    await db.refresh(user)
    assert user.default_location == KATHMANDU

    r = await client.patch("/api/v1/me", json={"default_location": None}, headers=auth(user))
    assert r.status_code == 200 and r.json()["default_location"] is None
    # Stored as a real SQL NULL, not as the JSON value null.
    assert await db.scalar(select(func.count()).select_from(User).where(User.default_location.is_(None))) == 1


@pytest.mark.parametrize(
    "location",
    [
        {"label": "Delhi", "lat": 28.6139, "lng": 77.2090},
        {"label": "Kathmandu, but the numbers are swapped", "lat": 85.3123, "lng": 27.7152},
        {"label": "Lhasa", "lat": 29.65, "lng": 91.1},
    ],
)
async def test_default_location_must_be_inside_nepal(client, auth, mk, location):
    user = await mk.user()
    r = await client.patch("/api/v1/me", json={"default_location": location}, headers=auth(user))
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "validation_error" and error["message"] == "Choose a place inside Nepal."
    assert error["details"][0]["field"] == "default_location"


@pytest.mark.parametrize(
    "location",
    [
        {"lat": 27.7, "lng": 85.3},
        {"label": "   ", "lat": 27.7, "lng": 85.3},
        {"label": "Thamel", "lat": "north", "lng": 85.3},
        {"label": "Thamel", "lat": 95, "lng": 85.3},
    ],
)
async def test_default_location_needs_a_label_and_real_coordinates(client, auth, mk, location):
    user = await mk.user()
    r = await client.patch("/api/v1/me", json={"default_location": location}, headers=auth(user))
    assert r.status_code == 422


async def test_notification_prefs_change_only_what_is_sent(client, auth, mk, db):
    user = await mk.user()
    r = await client.patch("/api/v1/me", json={"notification_prefs": {"marketing": True}}, headers=auth(user))
    assert r.status_code == 200
    assert r.json()["notification_prefs"] == {"booking_updates": True, "reminders": True, "marketing": True}
    r = await client.patch("/api/v1/me", json={"notification_prefs": {"reminders": False}}, headers=auth(user))
    assert r.json()["notification_prefs"] == {"booking_updates": True, "reminders": False, "marketing": True}
    await db.refresh(user)
    assert user.notification_prefs == {"booking_updates": True, "reminders": False, "marketing": True}


@pytest.mark.parametrize(
    "body",
    [
        {"notification_prefs": {"newsletter": True}},
        {"notification_prefs": {"marketing": None}},
        {"notification_prefs": {"marketing": "maybe"}},
        {"notification_prefs": None},
        {"name": None},
        {"name": "   "},
        {"name": "x" * 121},
    ],
)
async def test_invalid_profile_changes_are_rejected(client, auth, mk, body):
    user = await mk.user()
    r = await client.patch("/api/v1/me", json=body, headers=auth(user))
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


async def test_an_empty_patch_changes_nothing(client, auth, mk):
    user = await mk.user(name="Sita")
    r = await client.patch("/api/v1/me", json={}, headers=auth(user))
    assert r.status_code == 200 and r.json()["name"] == "Sita"


@pytest.mark.parametrize("field, value", [("role", "admin"), ("is_active", False), ("phone", "+9779800000000"), ("email", "x@y.com")])
async def test_patch_cannot_touch_protected_fields(client, auth, mk, db, field, value):
    user = await mk.user(phone=E164)
    r = await client.patch("/api/v1/me", json={field: value}, headers=auth(user))
    assert r.status_code == 422
    await db.refresh(user)
    assert user.role == UserRole.attendee and user.is_active and user.phone == E164 and user.email is None


# ------------------------------------------------------------ adding a phone or email
async def request_identifier(client, headers, identifier, channel="email"):
    return await client.post(
        "/api/v1/me/identifiers/request", json={"channel": channel, "identifier": identifier}, headers=headers
    )


async def verify_identifier(client, headers, identifier, code, channel="email"):
    return await client.post(
        "/api/v1/me/identifiers/verify",
        json={"channel": channel, "identifier": identifier, "code": code},
        headers=headers,
    )


async def test_add_an_email_to_a_phone_account(client, auth, mk, db):
    user = await mk.user(phone=E164)
    r = await request_identifier(client, auth(user), "Sita@Example.com")
    assert r.status_code == 200 and r.json() == {"expires_in": 300}
    assert console.outbox[-1].channel == "email" and console.outbox[-1].to == "sita@example.com"

    r = await verify_identifier(client, auth(user), "sita@example.com", auth.last_code())
    assert r.status_code == 200
    assert r.json()["email"] == "sita@example.com" and r.json()["phone"] == E164
    await db.refresh(user)
    assert user.email == "sita@example.com"


async def test_add_a_phone_to_an_email_account_and_sign_in_with_it_later(client, auth, mk, db):
    user = await mk.user(email="sita@example.com")
    assert (await request_identifier(client, auth(user), "9851234567", "phone")).status_code == 200
    assert console.outbox[-1].channel == "sms" and console.outbox[-1].to == "+9779851234567"
    r = await verify_identifier(client, auth(user), "9851234567", auth.last_code(), "phone")
    assert r.status_code == 200 and r.json()["phone"] == "+9779851234567"

    data = await auth.login(client, "9851234567")
    assert data["user"]["id"] == str(user.id)  # the same account, not a new one
    assert await db.scalar(select(func.count()).select_from(User)) == 1


async def test_an_identifier_that_belongs_to_another_account_is_refused(client, auth, mk):
    await mk.user(email="taken@example.com")
    await mk.user(phone="+9779851234567")
    user = await mk.user(phone=E164)
    r = await request_identifier(client, auth(user), "Taken@Example.com")
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_taken"
    assert console.outbox == []  # no code was sent to the other person's address

    owner_of_email = await mk.user(email="mine@example.com")
    r = await request_identifier(client, auth(owner_of_email), "9851234567", "phone")
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_taken"
    assert "phone number" in r.json()["error"]["message"]


async def test_taken_between_request_and_verify_is_refused_too(client, auth, mk, db):
    user = await mk.user(phone=E164)
    await request_identifier(client, auth(user), "late@example.com")
    code = auth.last_code()
    await mk.user(email="late@example.com")  # someone else signs up with it meanwhile
    r = await verify_identifier(client, auth(user), "late@example.com", code)
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_taken"
    await db.refresh(user)
    assert user.email is None


async def test_the_database_has_the_last_word_when_two_accounts_claim_the_same_address(client, auth, mk, db, monkeypatch):
    user = await mk.user(phone=E164)
    await request_identifier(client, auth(user), "race@example.com")
    code = auth.last_code()
    await mk.user(email="race@example.com")

    async def nobody_has_it(*args, **kwargs):  # the application-level check lost the race
        return None

    monkeypatch.setattr(accounts.auth_service, "find_user", nobody_has_it)
    r = await verify_identifier(client, auth(user), "race@example.com", code)
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_taken"


async def test_you_can_only_add_what_is_missing(client, auth, mk):
    user = await mk.user(phone=E164, email="sita@example.com")
    r = await request_identifier(client, auth(user), "9851234567", "phone")
    assert r.status_code == 409 and r.json()["error"]["code"] == "identifier_already_set"
    assert r.json()["error"]["message"] == "Your account already has a phone number."


async def test_wrong_code_does_not_add_the_identifier(client, auth, mk, db):
    user = await mk.user(phone=E164)
    await request_identifier(client, auth(user), "sita@example.com")
    real = auth.last_code()
    r = await verify_identifier(client, auth(user), "sita@example.com", "000000" if real != "000000" else "111111")
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_invalid"
    await db.refresh(user)
    assert user.email is None


async def test_a_login_code_cannot_be_used_to_add_an_identifier_and_the_other_way_round(client, auth, mk, db):
    user = await mk.user(phone=E164)
    await auth.request_code(client, "sita@example.com", "email")  # a sign-in code for that address
    r = await verify_identifier(client, auth(user), "sita@example.com", auth.last_code())
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"

    await request_identifier(client, auth(user), "other@example.com")  # an add-email code
    r = await client.post(
        "/api/v1/auth/otp/verify", json={"channel": "email", "identifier": "other@example.com", "code": auth.last_code()}
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


async def test_a_code_for_one_account_does_not_work_for_another(client, auth, mk):
    first, second = await mk.user(phone=E164), await mk.user(phone="+9779851234567")
    await request_identifier(client, auth(first), "shared@example.com")
    r = await verify_identifier(client, auth(second), "shared@example.com", auth.last_code())
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


async def test_dev_code_adds_an_identifier_in_development(client, auth, mk, override_settings):
    override_settings(environment="development", dev_otp_code="123456")
    user = await mk.user(phone=E164)
    r = await verify_identifier(client, auth(user), "dev@example.com", "123456")
    assert r.status_code == 200 and r.json()["email"] == "dev@example.com"


async def test_code_sends_are_limited_per_identifier_across_sign_in_and_adding(client, auth, mk):
    user = await mk.user(phone=E164)
    await auth.request_code(client, "sita@example.com", "email")
    await auth.request_code(client, "sita@example.com", "email")
    assert (await request_identifier(client, auth(user), "sita@example.com")).status_code == 200
    r = await request_identifier(client, auth(user), "sita@example.com")
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


# ------------------------------------------------------------ DELETE /me
async def future_booking(mk, user, **kw):
    host = await mk.host(await mk.user())
    listing = await mk.listing(host)
    return await mk.booking(listing, user=user, **kw)


async def test_delete_account_anonymises_it_and_keeps_the_money_trail(client, auth, mk, db):
    user = await mk.user(phone=E164, email="sita@example.com", name="Sita", role=UserRole.admin)
    host = await mk.host(await mk.user())
    listing = await mk.listing(host, starts_in_hours=-10)  # already over: no upcoming booking
    booking = await mk.booking(listing, user=user)
    payment = await mk.payment(booking, amount_npr=500)
    await mk.saved(user, await mk.listing(host))
    await mk.member(host, user, HostRole.staff)
    await client.patch("/api/v1/me", json={"default_location": KATHMANDU}, headers=auth(user))

    r = await client.delete("/api/v1/me", headers=auth(user))
    assert r.status_code == 204 and r.content == b""

    await db.refresh(user)
    assert (user.name, user.phone, user.email, user.default_location) == (None, None, None, None)
    assert user.is_active is False and user.deleted_at is not None and user.role == UserRole.attendee
    assert user.notification_prefs == {"booking_updates": True, "reminders": True, "marketing": False}
    # Bookings, tickets and payments are kept and still point at the (now anonymous) user.
    kept = await db.get(Booking, booking.id)
    assert kept.user_id == user.id
    assert payment.booking_id == kept.id
    assert await db.scalar(select(func.count()).select_from(SavedItem).where(SavedItem.user_id == user.id)) == 0
    assert await db.scalar(select(func.count()).select_from(HostMember).where(HostMember.user_id == user.id)) == 0
    audit = await db.scalar(select(AuditLog).where(AuditLog.action == "account.deleted"))
    assert audit.actor_user_id == user.id and audit.entity_id == str(user.id)


async def test_a_deleted_account_cannot_sign_in_again_but_its_phone_can_sign_up_afresh(client, auth, db):
    data = await auth.login(client, name="Sita")
    old_id = data["user"]["id"]
    headers = auth.bearer(data["access_token"])
    assert (await client.delete("/api/v1/me", headers=headers)).status_code == 204

    # The old session is gone: access token and refresh token both stop working.
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})).status_code == 401
    assert (await client.delete("/api/v1/me", headers=headers)).status_code == 401

    # The phone number is free again: signing in with it creates a brand-new account.
    fresh = await auth.login(client, name="Sita again")
    assert fresh["user"]["id"] != old_id and fresh["user"]["name"] == "Sita again"
    assert await db.scalar(select(func.count()).select_from(User)) == 2


async def test_upcoming_confirmed_booking_blocks_deletion(client, auth, mk, db):
    user = await mk.user()
    await future_booking(mk, user)
    r = await client.delete("/api/v1/me", headers=auth(user))
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "has_upcoming_bookings" and error["details"] == {"count": 1}
    assert "upcoming bookings" in error["message"]
    await db.refresh(user)
    assert user.is_active and user.deleted_at is None


async def test_a_pending_booking_with_a_live_hold_blocks_deletion(client, auth, mk):
    user = await mk.user()
    await future_booking(mk, user, status=BookingStatus.pending)
    r = await client.delete("/api/v1/me", headers=auth(user))
    assert r.status_code == 409 and r.json()["error"]["code"] == "has_upcoming_bookings"


@pytest.mark.parametrize(
    "status, kw",
    [
        (BookingStatus.pending, {"expires_at": utcnow() - timedelta(minutes=1)}),  # hold ran out, not swept yet
        (BookingStatus.cancelled, {}),
        (BookingStatus.expired, {}),
    ],
)
async def test_bookings_that_are_not_coming_up_do_not_block_deletion(client, auth, mk, status, kw):
    user = await mk.user()
    await future_booking(mk, user, status=status, **kw)
    assert (await client.delete("/api/v1/me", headers=auth(user))).status_code == 204


async def test_someone_elses_booking_or_a_finished_one_does_not_block_deletion(client, auth, mk):
    user = await mk.user()
    await future_booking(mk, await mk.user())
    host = await mk.host(await mk.user())
    past = await mk.listing(host, status=ListingStatus.ended, starts_in_hours=-48)
    await mk.booking(past, user=user)
    assert (await client.delete("/api/v1/me", headers=auth(user))).status_code == 204


async def test_the_only_owner_of_a_host_cannot_delete_the_account(client, auth, mk, db):
    owner = await mk.user()
    solo = await mk.host(owner, name="Solo Club")
    shared = await mk.host(owner, name="Shared Club")
    await mk.member(shared, await mk.user(), HostRole.owner)  # not the only owner here

    r = await client.delete("/api/v1/me", headers=auth(owner))
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "owns_hosts"
    assert error["details"] == {"hosts": [{"id": str(solo.id), "name": "Solo Club"}]}
    assert "Solo Club" in error["message"] and "Shared Club" not in error["message"]
    await db.refresh(owner)
    assert owner.deleted_at is None


async def test_a_co_owner_or_staff_member_can_delete_and_leaves_the_host(client, auth, mk, db):
    first, second, staff = await mk.user(), await mk.user(), await mk.user()
    host = await mk.host(first)
    await mk.member(host, second, HostRole.owner)
    await mk.member(host, staff, HostRole.staff)

    assert (await client.delete("/api/v1/me", headers=auth(first))).status_code == 204
    assert (await client.delete("/api/v1/me", headers=auth(staff))).status_code == 204
    members = (await db.scalars(select(HostMember).where(HostMember.host_id == host.id))).all()
    assert [(m.user_id, m.role) for m in members] == [(second.id, HostRole.owner)]
    # The last owner is now the only owner and is stuck with the host.
    assert (await client.delete("/api/v1/me", headers=auth(second))).status_code == 409


async def test_a_freed_phone_or_email_can_be_used_by_a_new_account(client, auth, mk, db):
    user = await mk.user(phone=E164, email="sita@example.com")
    await client.delete("/api/v1/me", headers=auth(user))
    newcomer = await mk.user(phone=E164, email="sita@example.com")
    assert newcomer.id != user.id
