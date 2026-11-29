"""The Alembic migration against the models. The schema comparison and the round trip need PostgreSQL (--pg)."""

import io

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app import migrations
from app.models import Base


def test_there_is_a_single_migration_head():
    script = ScriptDirectory.from_config(migrations.alembic_config("sqlite+aiosqlite://"))
    assert len(script.get_heads()) == 1


def test_the_migration_can_be_rendered_as_sql_for_postgresql():
    cfg = migrations.alembic_config("postgresql+asyncpg://user:pw@localhost/zoure")
    cfg.output_buffer = io.StringIO()
    command.upgrade(cfg, "head", sql=True)
    sql = cfg.output_buffer.getvalue()
    for fragment in (
        "CREATE TABLE users",
        "CONSTRAINT ck_users_role CHECK (role IN ('attendee', 'admin'))",
        "CREATE INDEX ix_listings_published_lat_lng ON listings (lat, lng) WHERE status = 'published'",
        "CREATE INDEX ix_bookings_pending_expires_at ON bookings (expires_at) WHERE status = 'pending'",
        "schedule JSONB",
        "created_at TIMESTAMP WITH TIME ZONE NOT NULL",
    ):
        assert fragment in sql, fragment


@pytest.mark.pg_only
async def test_the_migrated_schema_matches_the_models(engine):
    """Adding a column or index to app/models.py without a migration fails here."""

    def differences(conn):
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        return compare_metadata(context, Base.metadata)

    async with engine.connect() as conn:
        found = await conn.run_sync(differences)
    assert found == [], found


async def table_names(url: str) -> set[str]:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            return await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    finally:
        await engine.dispose()


@pytest.mark.pg_only
async def test_upgrade_then_downgrade_to_base_then_upgrade_again(pg_url):
    name = "zoure_migration_roundtrip"
    admin = create_async_engine(make_url(pg_url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        await conn.execute(text(f"CREATE DATABASE {name}"))
    url = make_url(pg_url).set(database=name).render_as_string(hide_password=False)
    try:
        migrations.upgrade(url)
        assert await table_names(url) == set(Base.metadata.tables) | {"alembic_version"}
        migrations.downgrade(url, "base")
        assert await table_names(url) == {"alembic_version"}  # nothing of ours is left behind
        migrations.upgrade(url)
        assert await table_names(url) == set(Base.metadata.tables) | {"alembic_version"}
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        await admin.dispose()
