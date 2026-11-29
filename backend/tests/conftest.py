"""Shared test fixtures.

By default tests run on in-memory SQLite and fakeredis: fast, no services.
`pytest --pg` (or ZOURE_TEST_PG=1) runs the SAME suite on embedded PostgreSQL 16 (needs pgserver:
`pip install -e ".[dev,devstack]"`). The server boots once per session, the schema comes from the
Alembic migration, and every table is emptied before each test.

Fixtures
  app, client    FastAPI app and an httpx AsyncClient talking to it in-process. Tests may add routes to `app`.
  db             AsyncSession for arranging and checking data. The factories commit; after the API changed
                 a row, `await db.refresh(obj)` to see it.
  sessionmaker   for tests that need more sessions (concurrency)
  redis          fakeredis shared with the app (OTP codes, rate limits, refresh tokens)
  override_settings(**changes)   change app settings for one test (undone afterwards)
  mk             factories for every model, see Factories below
  refuse         await refuse(lambda m: m.user(phone=None, email=None)): the database must reject it
  auth           access-token headers and OTP sign-in helpers, see AuthHelper below

Markers
  pg_only        skipped unless the suite runs with --pg
  concurrent     needs separate connections that really run in parallel: file-backed SQLite (one writer
                 at a time, BEGIN IMMEDIATE) or PostgreSQL
"""

import asyncio
import os
import re
import shutil
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from itertools import count
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEV_DATA = BACKEND_DIR / ".devdata"  # git-ignored scratch space (no system temp directories)

# Must be set before `app` is imported: settings are read at import time.
os.environ["ENVIRONMENT"] = "test"
os.environ["REDIS_URL"] = "fakeredis://"
os.environ["LOCAL_UPLOAD_DIR"] = str(DEV_DATA / "pytest-uploads")
for name in ("DEV_OTP_CODE", "JOBS_INLINE", "PAYMENTS_MODE", "FRONTEND_URL"):
    os.environ.pop(name, None)

import fakeredis  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event as sa_event  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import db as app_db  # noqa: E402
from app import redis as app_redis  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    AuditLog,
    Base,
    Booking,
    BookingStatus,
    CancelledBy,
    Host,
    HostMember,
    HostRole,
    HostType,
    Listing,
    ListingCategory,
    ListingImage,
    ListingKind,
    ListingStatus,
    Payment,
    PaymentProvider,
    PaymentStatus,
    Payout,
    PayoutMethod,
    PayoutRequest,
    PayoutRequestStatus,
    Refund,
    RefundReason,
    RefundStatus,
    Report,
    SavedItem,
    Slot,
    SlotInventory,
    SlotStatus,
    Ticket,
    TicketStatus,
    TicketType,
    User,
    UserRole,
    VerificationStatus,
    utcnow,
)
from app.redis import get_redis  # noqa: E402
from app.security import create_access_token, new_ticket_credentials  # noqa: E402
from app.services.messaging import console  # noqa: E402
from app.utils import slugify  # noqa: E402


# ------------------------------------------------------------------ pytest wiring
def pytest_addoption(parser):
    parser.addoption("--pg", action="store_true", default=False, help="run the suite on embedded PostgreSQL (pgserver)")


def use_pg(config) -> bool:
    return bool(config.getoption("--pg")) or os.environ.get("ZOURE_TEST_PG") == "1"


def pytest_configure(config):
    config.addinivalue_line("markers", "pg_only: needs PostgreSQL (run with --pg)")
    config.addinivalue_line(
        "markers",
        "concurrent: needs separate connections that really run in parallel (file-backed SQLite or PostgreSQL)",
    )


def pytest_collection_modifyitems(config, items):
    if use_pg(config):
        return
    skip = pytest.mark.skip(reason="needs PostgreSQL: run pytest --pg")
    for item in items:
        if "pg_only" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def _settings_and_dirs():
    get_settings.cache_clear()
    assert get_settings().environment == "test"
    yield
    shutil.rmtree(DEV_DATA / "pytest-uploads", ignore_errors=True)


def _run_in_thread(coro_fn: Callable, *args):
    """asyncio.run on a worker thread: safe whether or not an event loop is running here."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro_fn(*args))).result()


# ------------------------------------------------------------------ database
@pytest.fixture(scope="session")
def pg_url(request) -> Iterator[str | None]:
    """SQLAlchemy URL of the migrated PostgreSQL test database, or None when running on SQLite."""
    if not use_pg(request.config):
        yield None
        return
    import asyncpg
    import pgserver

    from app import migrations

    DEV_DATA.mkdir(exist_ok=True)
    server = pgserver.get_server(DEV_DATA / "pytest-pg", cleanup_mode="stop")

    async def recreate_database():
        conn = await asyncpg.connect(server.get_uri())
        try:
            await conn.execute("DROP DATABASE IF EXISTS zoure_test WITH (FORCE)")
            await conn.execute("CREATE DATABASE zoure_test")
        finally:
            await conn.close()

    _run_in_thread(recreate_database)
    url = server.get_uri(database="zoure_test").replace("postgresql://", "postgresql+asyncpg://", 1)
    migrations.upgrade(url)
    try:
        yield url
    finally:
        server.cleanup()


async def _empty_all_tables(conn) -> None:
    """DELETE children before parents. (TRUNCATE costs ~0.5 s per call on Windows, DELETE ~10 ms.)"""
    for table in reversed(Base.metadata.sorted_tables):
        await conn.execute(table.delete())


@pytest_asyncio.fixture
async def engine(request, pg_url) -> AsyncIterator:
    sqlite_file: Path | None = None
    if pg_url:
        eng = create_async_engine(pg_url)
        async with eng.begin() as conn:
            await _empty_all_tables(conn)
    elif request.node.get_closest_marker("concurrent"):
        # Separate connections like production. SQLite has no row locks, so every transaction starts with
        # BEGIN IMMEDIATE (one writer at a time): the same all-or-nothing serialisation row locks give.
        (DEV_DATA / "pytest-sqlite").mkdir(parents=True, exist_ok=True)
        sqlite_file = DEV_DATA / "pytest-sqlite" / f"{uuid.uuid4().hex}.db"
        eng = create_async_engine(f"sqlite+aiosqlite:///{sqlite_file}", connect_args={"timeout": 30})

        @sa_event.listens_for(eng.sync_engine, "connect")
        def _connect(dbapi, _):
            dbapi.isolation_level = None
            dbapi.execute("PRAGMA foreign_keys=ON")

        @sa_event.listens_for(eng.sync_engine, "begin")
        def _begin(conn):
            conn.exec_driver_sql("BEGIN IMMEDIATE")

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    else:
        eng = create_async_engine(
            "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )

        @sa_event.listens_for(eng.sync_engine, "connect")
        def _fk(dbapi, _):
            dbapi.execute("PRAGMA foreign_keys=ON")

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()
    if sqlite_file:
        sqlite_file.unlink(missing_ok=True)


@pytest_asyncio.fixture
async def sessionmaker(engine) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    sm = async_sessionmaker(engine, expire_on_commit=False)
    app_db._engine, app_db._sessionmaker = engine, sm
    yield sm
    app_db._engine = app_db._sessionmaker = None


@pytest_asyncio.fixture
async def db(sessionmaker) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


# ------------------------------------------------------------------ redis, app, client
@pytest_asyncio.fixture
async def redis():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    app_redis.set_redis(client)  # code that calls get_redis() outside a request sees it too
    yield client
    app_redis.set_redis(None)
    await client.flushall()
    await client.aclose()


@pytest.fixture
def app(redis, sessionmaker):
    application = create_app()
    application.dependency_overrides[get_redis] = lambda: redis
    console.outbox.clear()
    return application


@pytest_asyncio.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def override_settings(monkeypatch) -> Callable[..., Settings]:
    """override_settings(environment="development", dev_otp_code="123456"): applies until the test ends."""

    def apply(**changes) -> Settings:
        settings = get_settings()
        for name, value in changes.items():
            monkeypatch.setattr(settings, name, value)
        return settings

    return apply


# ------------------------------------------------------------------ factories
_AUTO = object()
_counter = count(1)

WEEKLY_HOURS = {
    "slot_minutes": 60,
    "advance_days": 30,
    "blackout_dates": [],
    "hours": {
        day: ([{"open": "10:00", "close": "21:00"}] if day != "sat" else [])
        for day in ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
    },
}


def _ticket_type(spec, position: int) -> TicketType:
    """(name, price_npr, capacity) or a dict of TicketType columns."""
    if isinstance(spec, TicketType):
        return spec
    if isinstance(spec, dict):
        return TicketType(position=position, **spec)
    name, price, capacity = spec
    return TicketType(name=name, price_npr=price, capacity=capacity, position=position)


class Factories:
    """Rows built straight in the database (no API calls) with valid, unique defaults. Every method commits
    and returns the new object; pass keyword arguments to override any column.

        owner = await mk.user()
        host = await mk.host(owner=owner, verified=True)
        listing = await mk.listing(host, tickets=[("General", 500, 50), ("VIP", 1500, 10)])
        booking = await mk.booking(listing, user=await mk.user())      # confirmed, tickets valid, seats counted

    Relationships are not lazy-loaded (see app/models.py): objects returned by mk.listing() and mk.booking()
    carry the children they created (listing.slots, listing.ticket_types, listing.images, booking.tickets);
    for anything else load it explicitly in the query.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    def using(self, session: AsyncSession) -> "Factories":
        """The same factories on another session (see the `refuse` fixture)."""
        return Factories(session)

    async def save(self, *objs):
        """Add any model instances, commit, return the first one."""
        self.db.add_all(objs)
        await self.db.commit()
        return objs[0]

    _save = save

    # ---- accounts
    async def user(
        self,
        *,
        phone=_AUTO,
        email: str | None = None,
        name: str | None = "Test User",
        role: UserRole = UserRole.attendee,
        is_active: bool = True,
        **kw,
    ) -> User:
        """phone defaults to a fresh unique Nepali mobile, unless you give an email (then there is none);
        pass phone=None for no phone."""
        if phone is _AUTO:
            phone = None if email else f"+97798{next(_counter):08d}"
        return await self._save(User(phone=phone, email=email, name=name, role=role, is_active=is_active, **kw))

    async def admin(self, **kw) -> User:
        return await self.user(role=UserRole.admin, **kw)

    async def host(
        self,
        owner: User | None = None,
        *,
        name: str = "Test Host",
        type: HostType = HostType.organizer,
        verified: bool = False,
        **kw,
    ) -> Host:
        """A host. With `owner` that user becomes its owner member; without, the host has no members."""
        n = next(_counter)
        host = Host(
            name=name,
            type=type,
            slug=kw.pop("slug", f"{slugify(name, 'host')}-{n}"),
            verification_status=VerificationStatus.verified if verified else VerificationStatus.none,
            social_links={},
            **kw,
        )
        await self._save(host)
        if owner is not None:
            await self.member(host, owner, HostRole.owner)
        return host

    async def owned_host(self, **kw) -> tuple[Host, User]:
        """(host, owner): a host together with a fresh owner."""
        owner = await self.user()
        return await self.host(owner, **kw), owner

    async def member(
        self, host: Host, user: User, role: HostRole = HostRole.staff, invited_by: User | None = None
    ) -> HostMember:
        return await self._save(
            HostMember(host_id=host.id, user_id=user.id, role=role, invited_by=invited_by.id if invited_by else None)
        )

    # ---- listings
    async def listing(
        self,
        host: Host,
        *,
        title: str = "Test listing",
        category: ListingCategory = ListingCategory.events,
        kind: ListingKind = ListingKind.one_time,
        status: ListingStatus = ListingStatus.published,
        starts_in_hours: float = 48,
        duration_hours: float = 3,
        tickets: list | None = None,
        slots: int | list[tuple[datetime, datetime]] | None = None,
        images: int = 0,
        **kw,
    ) -> Listing:
        """A listing with ticket types and slots.

        tickets   [(name, price_npr, capacity), ...] or dicts of TicketType columns. Default: one free
                  "General" ticket for 100 people per slot. [] = no ticket types.
        slots     None = one slot at the listing time (one_time) or 3 hourly slots from the start (always_on);
                  an int = that many hourly slots; a list of (starts_at, ends_at) pairs.
        images    how many gallery images to add.
        Other keyword arguments set Listing columns (lat=None, rules="...", published_at=...).
        """
        n = next(_counter)
        start = utcnow() + timedelta(hours=starts_in_hours)
        values: dict = {
            "host_id": host.id,
            "title": title,
            "slug": f"{slugify(title, 'listing')}-{n:04d}",
            "category": category,
            "kind": kind,
            "status": status,
            "description": "A friendly place for everyone in the neighbourhood.",
            "cover_image_url": "https://example.com/cover.jpg",
            "venue_name": "Test venue",
            "address": "Mahalaxmi, Lalitpur",
            "area": "Mahalaxmi",
            "lat": 27.6396,
            "lng": 85.3597,
        }
        if kind == ListingKind.one_time:
            values.update(starts_at=start, ends_at=start + timedelta(hours=duration_hours))
        else:
            values.update(schedule={**WEEKLY_HOURS, "hours": dict(WEEKLY_HOURS["hours"])})
        if status == ListingStatus.published:
            values["published_at"] = utcnow()
        values.update(kw)

        types = [_ticket_type(spec, i) for i, spec in enumerate([("General", 0, 100)] if tickets is None else tickets)]
        if types and "min_price_npr" not in kw:
            values["min_price_npr"] = min(t.price_npr for t in types)
            values["is_free"] = values["min_price_npr"] == 0
        listing = Listing(**values)
        listing.ticket_types = types

        if slots is None:
            slots = 1 if kind == ListingKind.one_time else 3
        if isinstance(slots, int):
            first = listing.starts_at or start
            pairs = [(first + timedelta(hours=i), first + timedelta(hours=i + 1)) for i in range(slots)]
            if kind == ListingKind.one_time and slots == 1 and listing.starts_at and listing.ends_at:
                pairs = [(listing.starts_at, listing.ends_at)]
        else:
            pairs = slots
        listing.slots = [Slot(starts_at=s, ends_at=e) for s, e in pairs]
        listing.images = [
            ListingImage(url=f"https://example.com/gallery-{i}.jpg", position=i) for i in range(images)
        ]
        return await self._save(listing)

    async def ticket_type(self, listing: Listing, *, name: str = "General", price_npr: int = 0, capacity: int = 100, **kw) -> TicketType:
        return await self._save(TicketType(listing_id=listing.id, name=name, price_npr=price_npr, capacity=capacity, **kw))

    async def slot(
        self, listing: Listing, *, starts_at: datetime | None = None, hours: float = 1, status: SlotStatus = SlotStatus.open
    ) -> Slot:
        starts_at = starts_at or utcnow() + timedelta(days=1)
        return await self._save(
            Slot(listing_id=listing.id, starts_at=starts_at, ends_at=starts_at + timedelta(hours=hours), status=status)
        )

    async def image(self, listing: Listing, *, url: str | None = None, position: int = 0) -> ListingImage:
        return await self._save(
            ListingImage(listing_id=listing.id, url=url or f"https://example.com/image-{next(_counter)}.jpg", position=position)
        )

    async def inventory(self, slot: Slot, ticket_type: TicketType, *, sold: int = 0) -> SlotInventory:
        """Set the seats sold for (slot, ticket type), creating the row if needed."""
        row = await self.db.get(SlotInventory, (slot.id, ticket_type.id))
        if row is None:
            row = SlotInventory(slot_id=slot.id, ticket_type_id=ticket_type.id, sold=sold)
            self.db.add(row)
        else:
            row.sold = sold
        await self.db.commit()
        return row

    # ---- bookings and money
    async def booking(
        self,
        listing: Listing,
        *,
        user: User | None = None,
        slot: Slot | None = None,
        status: BookingStatus = BookingStatus.confirmed,
        items: list[tuple[TicketType, int]] | None = None,
        ticket_status: TicketStatus | None = None,
        **kw,
    ) -> Booking:
        """A booking with one Ticket per unit, as the API would leave it, but without payment.

        items          [(ticket_type, quantity), ...]; default one of the listing's first ticket type
        slot           default: the listing's first slot
        ticket_status  default follows the booking: pending -> pending, confirmed -> valid, otherwise cancelled
        Pending and confirmed bookings count their seats in slot_inventory; pending ones get a hold that
        ends in BOOKING_HOLD_MINUTES. Keyword arguments set Booking columns.
        """
        user = user or await self.user()
        slot = slot or listing.slots[0]
        items = items or [(listing.ticket_types[0], 1)]
        now = utcnow()
        defaults = {"total_npr": sum(tt.price_npr * qty for tt, qty in items)}
        if status == BookingStatus.pending:
            defaults["expires_at"] = now + timedelta(minutes=get_settings().booking_hold_minutes)
        elif status == BookingStatus.confirmed:
            defaults["confirmed_at"] = now
        elif status == BookingStatus.expired:
            defaults["expires_at"] = now - timedelta(minutes=1)
        else:
            defaults.update(cancelled_at=now, cancelled_by=CancelledBy.user)
        booking = Booking(user_id=user.id, listing_id=listing.id, slot_id=slot.id, status=status, **{**defaults, **kw})

        default_ticket_status = {
            BookingStatus.pending: TicketStatus.pending,
            BookingStatus.confirmed: TicketStatus.valid,
        }.get(status, TicketStatus.cancelled)
        booking.tickets = []
        for tt, qty in items:
            for _ in range(qty):
                ticket_id = uuid.uuid4()
                nonce, token_hash = new_ticket_credentials(ticket_id)
                booking.tickets.append(
                    Ticket(
                        id=ticket_id,
                        listing_id=listing.id,
                        slot_id=slot.id,
                        ticket_type_id=tt.id,
                        status=ticket_status or default_ticket_status,
                        token_hash=token_hash,
                        token_nonce=nonce,
                        admits=tt.admits,
                        unit_price_npr=tt.price_npr,
                    )
                )
        self.db.add(booking)
        if status in (BookingStatus.pending, BookingStatus.confirmed):
            for tt, qty in items:
                row = await self.db.get(SlotInventory, (slot.id, tt.id))
                if row is None:
                    self.db.add(SlotInventory(slot_id=slot.id, ticket_type_id=tt.id, sold=qty))
                else:
                    row.sold += qty
        await self.db.commit()
        return booking

    async def ticket(
        self, booking: Booking, ticket_type: TicketType, *, status: TicketStatus = TicketStatus.valid, **kw
    ) -> Ticket:
        """One more ticket on an existing booking (does not touch slot_inventory)."""
        ticket_id = uuid.uuid4()
        nonce, token_hash = new_ticket_credentials(ticket_id)
        return await self._save(
            Ticket(
                id=ticket_id,
                booking_id=booking.id,
                listing_id=booking.listing_id,
                slot_id=booking.slot_id,
                ticket_type_id=ticket_type.id,
                status=status,
                token_hash=token_hash,
                token_nonce=nonce,
                admits=ticket_type.admits,
                unit_price_npr=ticket_type.price_npr,
                **kw,
            )
        )

    async def payment(
        self,
        booking: Booking,
        *,
        provider: PaymentProvider = PaymentProvider.mock,
        status: PaymentStatus = PaymentStatus.completed,
        amount_npr: int | None = None,
        **kw,
    ) -> Payment:
        values = {"provider_ref": f"ref-{uuid.uuid4().hex[:12]}"}
        if status == PaymentStatus.completed:
            values["completed_at"] = utcnow()
        return await self._save(
            Payment(
                booking_id=booking.id,
                provider=provider,
                status=status,
                amount_npr=amount_npr or booking.total_npr or 100,
                **{**values, **kw},
            )
        )

    async def refund(
        self,
        payment: Payment,
        *,
        amount_npr: int | None = None,
        reason: RefundReason = RefundReason.attendee_cancelled,
        status: RefundStatus = RefundStatus.pending,
        **kw,
    ) -> Refund:
        return await self._save(
            Refund(
                booking_id=payment.booking_id,
                payment_id=payment.id,
                amount_npr=amount_npr or payment.amount_npr,
                reason=reason,
                status=status,
                **kw,
            )
        )

    async def payout_request(
        self,
        host: Host,
        *,
        amount_npr: int = 1000,
        method: PayoutMethod = PayoutMethod.bank,
        status: PayoutRequestStatus = PayoutRequestStatus.requested,
        **kw,
    ) -> PayoutRequest:
        return await self._save(
            PayoutRequest(
                host_id=host.id,
                amount_npr=amount_npr,
                method=method,
                status=status,
                account_details={"account_name": "Test Host", "account_number": "0123456789"},
                **kw,
            )
        )

    async def payout(self, request: PayoutRequest, *, reference: str = "TXN-1", **kw) -> Payout:
        return await self._save(
            Payout(host_id=request.host_id, payout_request_id=request.id, amount_npr=request.amount_npr, reference=reference, **kw)
        )

    # ---- engagement and moderation
    async def saved(self, user: User, listing: Listing) -> SavedItem:
        return await self._save(SavedItem(user_id=user.id, listing_id=listing.id))

    async def report(self, listing: Listing, reporter: User, *, reason: str = "inaccurate", **kw) -> Report:
        return await self._save(Report(listing_id=listing.id, reporter_user_id=reporter.id, reason=reason, **kw))

    async def audit(
        self, actor: User | None = None, *, action: str = "test.action", entity_type: str = "test", entity_id=None, data=None
    ) -> AuditLog:
        return await self._save(
            AuditLog(
                actor_user_id=actor.id if actor else None,
                action=action,
                entity_type=entity_type,
                entity_id=str(entity_id) if entity_id else None,
                data=data,
            )
        )


@pytest.fixture
def mk(db) -> Factories:
    return Factories(db)


@pytest.fixture
def refuse(mk, sessionmaker):
    """The database must refuse this. Runs it on a separate session, so objects already loaded in `db`
    stay usable (a rollback would expire them, and async code cannot reload expired attributes).

        await refuse(lambda m: m.user(phone=None, email=None))                       # a factory
        await refuse(lambda m: m.db.execute(delete(Listing).where(...)))             # a statement
        await refuse(lambda m: m.save(Slot(listing_id=..., starts_at=b, ends_at=a)))  # a row built by hand
    """

    async def check(create: Callable[[Factories], object], error=IntegrityError):
        async with sessionmaker() as other:
            with pytest.raises(error):
                await create(mk.using(other))

    return check


# ------------------------------------------------------------------ auth helpers
class AuthHelper:
    """Sign-in helpers.

        headers = auth(user)                                 # Authorization header, no network
        data = await auth.login(client, "9841234567")        # real OTP flow; returns the verify response JSON
        headers = auth.bearer(data["access_token"])
    """

    PHONE = "9841234567"

    def __call__(self, user: User) -> dict[str, str]:
        token, _ = create_access_token(user.id)
        return self.bearer(token)

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    @staticmethod
    def last_code() -> str:
        """The 6-digit code in the most recent SMS/email the app 'sent'."""
        return re.search(r"(\d{6})", console.outbox[-1].body).group(1)

    async def request_code(self, client: AsyncClient, identifier: str = PHONE, channel: str = "phone"):
        return await client.post("/api/v1/auth/otp/request", json={"channel": channel, "identifier": identifier})

    async def login(
        self, client: AsyncClient, identifier: str = PHONE, channel: str = "phone", name: str | None = None
    ) -> dict:
        """Request a code, read it from the outbox and verify it. Returns {access_token, refresh_token, user, ...}."""
        r = await self.request_code(client, identifier, channel)
        assert r.status_code == 200, r.text
        body = {"channel": channel, "identifier": identifier, "code": self.last_code()}
        if name:
            body["name"] = name
        r = await client.post("/api/v1/auth/otp/verify", json=body)
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def auth() -> AuthHelper:
    return AuthHelper()
