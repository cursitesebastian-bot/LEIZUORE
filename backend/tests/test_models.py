"""The data model as the database enforces it. Runs on SQLite (create_all) and PostgreSQL (Alembic migration).

`refuse` (see conftest) runs a failing statement on a separate session, so objects built earlier in the
test stay usable.
"""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import InvalidRequestError, StatementError
from sqlalchemy.orm import selectinload

from app.models import (
    Base,
    Booking,
    BookingStatus,
    Host,
    HostMember,
    HostRole,
    Listing,
    ListingImage,
    ListingKind,
    Payment,
    PayoutRequestStatus,
    Slot,
    SlotInventory,
    Ticket,
    TicketStatus,
    TicketType,
    User,
    utcnow,
)
from app.utils import RESERVED_HOST_SLUGS


async def count(db, model) -> int:
    return await db.scalar(select(func.count()).select_from(model))


# ------------------------------------------------------------ factories
async def test_every_factory_builds_valid_rows(mk, db):
    admin = await mk.admin()
    host, owner = await mk.owned_host(verified=True)
    staff = await mk.user(email="staff@example.com")
    await mk.member(host, staff, HostRole.staff, invited_by=owner)
    one_time = await mk.listing(
        host,
        images=2,
        tickets=[("General", 500, 50), {"name": "VIP", "price_npr": 1500, "capacity": 5, "kind": "vip"}],
    )
    always_on = await mk.listing(host, kind=ListingKind.always_on, slots=5, tickets=[])
    extra_slot = await mk.slot(one_time)
    extra_type = await mk.ticket_type(one_time, name="Late entry", price_npr=300, capacity=20)
    await mk.image(one_time, position=5)
    await mk.inventory(extra_slot, extra_type, sold=3)
    attendee = await mk.user()
    booking = await mk.booking(one_time, user=attendee, items=[(one_time.ticket_types[0], 2)])
    await mk.ticket(booking, one_time.ticket_types[1])
    payment = await mk.payment(booking)
    refund = await mk.refund(payment)
    request = await mk.payout_request(host, status=PayoutRequestStatus.approved)
    await mk.payout(request)
    await mk.saved(attendee, one_time)
    await mk.report(one_time, attendee)
    await mk.audit(admin, entity_id=host.id, data={"why": "smoke"})

    assert len(one_time.slots) == 1 and len(one_time.ticket_types) == 2 and len(one_time.images) == 2
    assert len(always_on.slots) == 5 and always_on.ticket_types == [] and always_on.min_price_npr is None
    assert one_time.min_price_npr == 500 and one_time.is_free is False
    assert len(booking.tickets) == 2 and refund.amount_npr == payment.amount_npr == 1000
    for model in Base.__subclasses__():
        assert await count(db, model) >= 1, model.__name__


async def test_booking_factory_counts_seats_like_the_api_would(mk, db):
    listing = await mk.listing(await mk.host(), tickets=[("General", 100, 10)])
    general, slot = listing.ticket_types[0], listing.slots[0]

    async def sold() -> int:
        return await db.scalar(select(SlotInventory.sold).where(SlotInventory.slot_id == slot.id))

    confirmed = await mk.booking(listing, items=[(general, 2)])
    assert confirmed.status == BookingStatus.confirmed and confirmed.total_npr == 200
    assert {t.status for t in confirmed.tickets} == {TicketStatus.valid} and await sold() == 2
    pending = await mk.booking(listing, status=BookingStatus.pending)
    assert pending.expires_at > utcnow() and {t.status for t in pending.tickets} == {TicketStatus.pending}
    assert await sold() == 3
    for status in (BookingStatus.cancelled, BookingStatus.expired):  # these do not hold seats
        gone = await mk.booking(listing, status=status)
        assert {t.status for t in gone.tickets} == {TicketStatus.cancelled}
    assert await sold() == 3


async def test_factories_hand_out_unique_values(mk):
    users = [await mk.user() for _ in range(3)]
    assert len({u.phone for u in users}) == 3
    host = await mk.host()
    listings = [await mk.listing(host, title="Same title") for _ in range(3)]
    assert len({listing.slug for listing in listings}) == 3


# ------------------------------------------------------------ users and hosts
async def test_users_need_a_phone_or_an_email_unless_deleted(mk, refuse):
    await refuse(lambda m: m.user(phone=None, email=None))
    assert (await mk.user(phone=None, email=None, deleted_at=utcnow(), is_active=False)).phone is None


async def test_phone_and_email_are_unique_and_email_is_lowercase(mk, refuse):
    await mk.user(phone="+9779841234567", email="a@example.com")
    await refuse(lambda m: m.user(phone="+9779841234567"))
    await refuse(lambda m: m.user(email="a@example.com"))
    await refuse(lambda m: m.user(email="Mixed@Example.com"))  # the CHECK makes the unique index case-insensitive
    assert (await mk.user(phone=None, email="b@example.com")).email == "b@example.com"


async def test_the_database_refuses_roles_and_statuses_outside_the_contract(mk, refuse):
    host, _ = await mk.owned_host()
    await mk.booking(await mk.listing(host))
    for table, column, bad in (
        ("users", "role", "organizer"),  # hosting is a membership, not a role
        ("listings", "status", "live"),
        ("listings", "category", "nightlife"),
        ("bookings", "status", "paid"),
        ("hosts", "type", "club"),
    ):
        await refuse(lambda m: m.db.execute(text(f"UPDATE {table} SET {column} = :bad"), {"bad": bad}))


async def test_host_slugs_are_unique_and_never_reserved(mk, refuse):
    await mk.host(slug="himalayan-run-club")
    await refuse(lambda m: m.host(slug="himalayan-run-club"))
    for reserved in sorted(RESERVED_HOST_SLUGS):
        await refuse(lambda m: m.host(slug=reserved))
    assert (await mk.host(slug="administrators")).slug == "administrators"  # only the exact words are reserved


async def test_platform_fee_is_between_0_and_50_percent_and_defaults_from_settings(mk, refuse, override_settings):
    assert (await mk.host()).platform_fee_bps == 800
    override_settings(default_platform_fee_bps=500)
    assert (await mk.host()).platform_fee_bps == 500
    assert (await mk.host(platform_fee_bps=0)).platform_fee_bps == 0
    await refuse(lambda m: m.host(platform_fee_bps=5001))
    await refuse(lambda m: m.host(platform_fee_bps=-1))


async def test_a_user_is_a_member_of_a_host_once(mk, refuse):
    host, owner = await mk.owned_host()
    await refuse(lambda m: m.member(host, owner, HostRole.staff))
    other = await mk.host()
    assert (await mk.member(other, owner, HostRole.staff)).role == HostRole.staff  # another host is fine


# ------------------------------------------------------------ listings, slots, tickets
async def test_listing_slugs_are_unique_and_places_are_on_earth(mk, refuse):
    host = await mk.host()
    first = await mk.listing(host)
    await refuse(lambda m: m.listing(host, slug=first.slug))
    await refuse(lambda m: m.listing(host, lat=91))
    await refuse(lambda m: m.listing(host, lng=-181))
    await refuse(lambda m: m.listing(host, age_min=-1))
    await refuse(lambda m: m.listing(host, min_price_npr=-5))
    assert (await mk.listing(host, lat=None, lng=None)).lat is None


async def test_one_time_listings_must_end_after_they_start(mk, refuse):
    host = await mk.host()
    start = utcnow() + timedelta(days=3)
    await refuse(lambda m: m.listing(host, starts_at=start, ends_at=start, slots=[(start, start + timedelta(hours=1))]))
    draft = await mk.listing(host, starts_at=None, ends_at=None, slots=0)  # drafts may have no times yet
    assert draft.starts_at is None


async def test_slots_are_unique_per_listing_start_and_end_after_they_start(mk, refuse):
    host = await mk.host()
    listing = await mk.listing(host)
    start = listing.slots[0].starts_at
    await refuse(lambda m: m.slot(listing, starts_at=start))
    other = await mk.listing(host)
    assert (await mk.slot(other, starts_at=start)).starts_at == start
    await refuse(lambda m: m.save(Slot(listing_id=listing.id, starts_at=start + timedelta(days=1), ends_at=start)))


@pytest.mark.parametrize(
    "bad",
    [
        {"price_npr": -1},
        {"capacity": 0},
        {"max_per_user": 0},
        {"admits": 0},
        {"party_min": 0},
        {"party_min": 4, "party_max": 2},
    ],
)
async def test_ticket_types_must_have_sensible_numbers(mk, refuse, bad):
    listing = await mk.listing(await mk.host(), tickets=[])
    await refuse(lambda m: m.ticket_type(listing, **bad))
    ok = await mk.ticket_type(listing, price_npr=0, capacity=1, admits=6, kind="table", party_min=2, party_max=6)
    assert ok.admits == 6


async def test_sold_seats_cannot_be_negative_and_have_one_row_per_slot_and_type(mk, refuse):
    listing = await mk.listing(await mk.host())
    slot, general = listing.slots[0], listing.ticket_types[0]
    await mk.inventory(slot, general, sold=1)
    await refuse(lambda m: m.save(SlotInventory(slot_id=slot.id, ticket_type_id=general.id, sold=0)))
    await refuse(
        lambda m: m.db.execute(SlotInventory.__table__.update().where(SlotInventory.slot_id == slot.id).values(sold=-1))
    )


# ------------------------------------------------------------ bookings and money
async def test_idempotency_keys_are_unique_per_user_only(mk, refuse, db):
    listing = await mk.listing(await mk.host())
    alice, bob = await mk.user(), await mk.user()
    await mk.booking(listing, user=alice, idempotency_key="key-12345678")
    await refuse(lambda m: m.booking(listing, user=alice, idempotency_key="key-12345678"))
    await mk.booking(listing, user=bob, idempotency_key="key-12345678")
    await mk.booking(listing, user=alice)  # no key: any number of them
    await mk.booking(listing, user=alice)
    assert await count(db, Booking) == 4


async def test_booking_amounts_are_consistent(mk, refuse):
    listing = await mk.listing(await mk.host(), tickets=[("General", 1000, 10)])
    await refuse(lambda m: m.booking(listing, total_npr=-1))
    await refuse(lambda m: m.booking(listing, platform_fee_npr=1001))  # a fee larger than the booking
    await refuse(lambda m: m.booking(listing, party_size=0))
    assert (await mk.booking(listing, platform_fee_npr=80)).platform_fee_npr == 80


async def test_ticket_tokens_payment_refs_and_payouts_are_unique(mk, refuse):
    listing = await mk.listing(await mk.host(), tickets=[("General", 100, 10)])
    booking = await mk.booking(listing)
    existing = booking.tickets[0]
    await refuse(
        lambda m: m.save(
            Ticket(
                booking_id=booking.id,
                listing_id=listing.id,
                slot_id=booking.slot_id,
                ticket_type_id=existing.ticket_type_id,
                token_hash=existing.token_hash,
                token_nonce="n",
            )
        )
    )

    payment = await mk.payment(booking, provider_ref="khalti-abc")
    await refuse(lambda m: m.payment(booking, provider_ref="khalti-abc"))
    await refuse(
        lambda m: m.save(Payment(booking_id=booking.id, provider="mock", amount_npr=0, provider_ref="free-payment"))
    )

    host = await mk.host()
    request = await mk.payout_request(host)
    await mk.payout(request)
    await refuse(lambda m: m.payout(request))  # one payout per request
    await refuse(lambda m: m.payout_request(host, amount_npr=0))
    assert payment.provider_ref == "khalti-abc"


async def test_payment_initiation_is_idempotent_per_booking_and_key(mk, refuse):
    booking = await mk.booking(await mk.listing(await mk.host(), tickets=[("General", 100, 10)]))
    await mk.payment(booking, idempotency_key="pay-key-1234")
    await refuse(lambda m: m.payment(booking, idempotency_key="pay-key-1234"))
    assert (await mk.payment(booking, idempotency_key="pay-key-5678")).idempotency_key == "pay-key-5678"


async def test_saved_items_are_unique_per_user_and_listing(mk, refuse):
    listing = await mk.listing(await mk.host())
    user = await mk.user()
    await mk.saved(user, listing)
    await refuse(lambda m: m.saved(user, listing))
    await mk.saved(await mk.user(), listing)


# ------------------------------------------------------------ deletes
async def test_deleting_a_draft_listing_removes_its_children(mk, db):
    listing = await mk.listing(await mk.host(), images=2, tickets=[("General", 0, 10)])
    await mk.inventory(listing.slots[0], listing.ticket_types[0], sold=0)
    await db.execute(delete(Listing).where(Listing.id == listing.id))
    await db.commit()
    for model in (Slot, TicketType, SlotInventory, ListingImage):
        assert await count(db, model) == 0, model.__name__


async def test_listings_and_bookings_with_history_cannot_be_deleted(mk, refuse, db):
    listing = await mk.listing(await mk.host())
    booking = await mk.booking(listing)
    await mk.payment(booking)
    await refuse(lambda m: m.db.execute(delete(Listing).where(Listing.id == listing.id)))
    await refuse(lambda m: m.db.execute(delete(Booking).where(Booking.id == booking.id)))  # a payment points at it
    await refuse(lambda m: m.db.execute(delete(Host).where(Host.id == listing.host_id)))
    assert await count(db, Booking) == 1


async def test_deleting_a_booking_without_payments_removes_its_tickets(mk, db):
    booking = await mk.booking(await mk.listing(await mk.host()))
    await db.execute(delete(Booking).where(Booking.id == booking.id))
    await db.commit()
    assert await count(db, Ticket) == 0


# ------------------------------------------------------------ column types and relationships
async def test_timestamps_come_back_as_utc_and_naive_values_are_refused(mk, refuse, db):
    host = await mk.host()
    kathmandu = timezone(timedelta(hours=5, minutes=45))
    start = datetime(2027, 1, 15, 18, 30, tzinfo=kathmandu)
    listing = await mk.listing(host, starts_at=start, ends_at=start + timedelta(hours=2), slots=0)
    await db.refresh(listing)  # what the database returns, not what was assigned
    assert listing.starts_at == start and listing.starts_at.tzinfo is UTC
    assert (listing.starts_at.hour, listing.starts_at.minute) == (12, 45)

    naive = datetime(2027, 1, 1, 10, 0)
    await refuse(lambda m: m.listing(host, starts_at=naive, ends_at=naive + timedelta(hours=2), slots=0), (ValueError, StatementError))


async def test_json_none_is_a_sql_null_and_collections_default_to_empty(mk, db):
    listing = await mk.listing(await mk.host(), kind=ListingKind.one_time)
    assert listing.schedule is None and listing.attributes == {} and listing.whats_included == []
    assert await db.scalar(select(func.count()).select_from(Listing).where(Listing.schedule.is_(None))) == 1
    user = await mk.user()
    assert user.default_location is None and user.notification_prefs["marketing"] is False


async def test_relationships_must_be_loaded_explicitly(mk, sessionmaker):
    host, owner = await mk.owned_host()
    listing = await mk.listing(host, images=1)
    async with sessionmaker() as session:
        loaded = await session.get(Listing, listing.id)
        with pytest.raises(InvalidRequestError):
            _ = loaded.ticket_types  # no hidden lazy loading in async code

        loaded = await session.scalar(
            select(Listing)
            .where(Listing.id == listing.id)
            .options(
                selectinload(Listing.ticket_types),
                selectinload(Listing.slots),
                selectinload(Listing.images),
                selectinload(Listing.host),
            )
        )
        assert len(loaded.ticket_types) == 1 and len(loaded.slots) == 1 and len(loaded.images) == 1
        assert loaded.host.id == host.id

        member = await session.scalar(
            select(HostMember)
            .where(HostMember.user_id == owner.id)
            .options(selectinload(HostMember.host), selectinload(HostMember.user))
        )
        assert member.host.name == "Test Host" and member.user.id == owner.id
        user = await session.scalar(select(User).where(User.id == owner.id).options(selectinload(User.memberships)))
        assert [m.role for m in user.memberships] == [HostRole.owner]


async def test_ordered_collections_come_back_in_order(mk, sessionmaker):
    now = utcnow()
    listing = await mk.listing(
        await mk.host(),
        tickets=[("Third", 0, 1), ("First", 0, 1), ("Second", 0, 1)],
        slots=[(now + timedelta(days=d), now + timedelta(days=d, hours=1)) for d in (3, 1, 2)],
    )
    async with sessionmaker() as session:
        loaded = await session.scalar(
            select(Listing)
            .where(Listing.id == listing.id)
            .options(selectinload(Listing.ticket_types), selectinload(Listing.slots))
        )
        assert [t.name for t in loaded.ticket_types] == ["Third", "First", "Second"]  # by `position`
        assert [s.starts_at for s in loaded.slots] == sorted(s.starts_at for s in loaded.slots)


# ------------------------------------------------------------ schema shape
CONTRACT_INDEXES = {
    "listings": {
        "ix_listings_host_status",
        "ix_listings_published_category_starts_at",
        "ix_listings_published_lat_lng",
        "ix_listings_status_kind_ends_at",
    },
    "listing_images": {"ix_listing_images_listing_id"},
    "slots": {"ix_slots_starts_at"},
    "host_members": {"ix_host_members_user_id"},
    "bookings": {
        "ix_bookings_listing_status",
        "ix_bookings_slot_status",
        "ix_bookings_user_created_at",
        "ix_bookings_pending_expires_at",
    },
    "tickets": {"ix_tickets_listing_status", "ix_tickets_slot_status", "ix_tickets_booking_id"},
    "audit_log": {"ix_audit_log_entity"},
}
CONTRACT_UNIQUES = {
    "users": {("phone",), ("email",)},
    "hosts": {("slug",)},
    "host_members": {("host_id", "user_id")},
    "listings": {("slug",)},
    "slots": {("listing_id", "starts_at")},
    "bookings": {("user_id", "idempotency_key")},
    "tickets": {("token_hash",)},
    "payments": {("provider_ref",)},
    "payouts": {("payout_request_id",)},
    "saved_items": {("user_id", "listing_id")},
}


async def test_the_database_has_every_index_and_unique_constraint_of_the_contract(engine):
    def read(conn):
        insp = inspect(conn)
        indexes = {t: {i["name"] for i in insp.get_indexes(t)} for t in CONTRACT_INDEXES}
        uniques = {
            t: {tuple(u["column_names"]) for u in insp.get_unique_constraints(t)}
            | {tuple(i["column_names"]) for i in insp.get_indexes(t) if i.get("unique")}
            for t in CONTRACT_UNIQUES
        }
        return indexes, uniques

    async with engine.connect() as conn:
        indexes, uniques = await conn.run_sync(read)
    for table, expected in CONTRACT_INDEXES.items():
        assert expected <= indexes[table], f"{table}: missing {expected - indexes[table]}"
    for table, expected in CONTRACT_UNIQUES.items():
        assert expected <= uniques[table], f"{table}: missing {expected - uniques[table]}"


def test_partial_indexes_are_declared_for_both_postgresql_and_sqlite():
    partial = {}
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            where = {d: index.dialect_options[d]["where"] for d in ("postgresql", "sqlite")}
            assert (where["postgresql"] is None) == (where["sqlite"] is None), index.name
            if where["postgresql"] is not None:
                partial[index.name] = str(where["postgresql"])
    assert partial == {
        "ix_listings_published_category_starts_at": "status = 'published'",
        "ix_listings_published_lat_lng": "status = 'published'",
        "ix_bookings_pending_expires_at": "status = 'pending'",
    }


def test_every_table_of_the_contract_exists():
    assert set(Base.metadata.tables) == {
        "users", "hosts", "host_members", "listings", "listing_images", "slots", "ticket_types", "slot_inventory",
        "bookings", "tickets", "payments", "refunds", "payout_requests", "payouts", "saved_items", "reports", "audit_log",
    }
