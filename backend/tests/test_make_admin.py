import importlib.util

import pytest
from sqlalchemy import select

from app.models import AuditLog, User, UserRole
from conftest import BACKEND_DIR

spec = importlib.util.spec_from_file_location("make_admin", BACKEND_DIR / "scripts" / "make_admin.py")
make_admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_admin)


@pytest.mark.parametrize("spelling", ["9841234567", "+977 984-1234567", "009779841234567"])
async def test_promote_by_phone(db, mk, spelling):
    user = await mk.user(phone="+9779841234567")
    message = await make_admin.run(spelling)
    assert message == f"{spelling} is now an admin."
    await db.refresh(user)
    assert user.role == UserRole.admin


async def test_promote_by_email_ignores_case_and_leaves_hosting_alone(db, mk):
    user = await mk.user(email="ram@example.com")
    await make_admin.run("Ram@Example.com")
    await db.refresh(user)
    assert user.role == UserRole.admin


async def test_revoke_returns_the_account_to_normal(db, mk):
    user = await mk.admin(phone="+9779841234567")
    assert "normal account again" in await make_admin.run("9841234567", revoke=True)
    await db.refresh(user)
    assert user.role == UserRole.attendee


async def test_unknown_people_are_not_created_unless_asked(db, mk):
    for kwargs in ({}, {"revoke": True}, {"revoke": True, "create": True}):
        with pytest.raises(SystemExit, match="sign in once"):
            await make_admin.run("9851234567", **kwargs)
    assert (await db.scalars(select(User))).all() == []


async def test_create_makes_an_admin_account_that_their_first_sign_in_lands_on(client, auth, db):
    await make_admin.run("9851234567", create=True)
    created = await db.scalar(select(User).where(User.phone == "+9779851234567"))
    assert created.role == UserRole.admin and created.name is None

    data = await auth.login(client, "9851234567", name="Maya")
    assert data["user"]["id"] == str(created.id) and data["user"]["role"] == "admin" and data["user"]["name"] == "Maya"
    assert len((await db.scalars(select(User))).all()) == 1


@pytest.mark.parametrize("bad", ["12345", "not an email@", "+14155550123"])
async def test_a_bad_phone_or_email_is_explained(bad):
    with pytest.raises(SystemExit) as exit_:
        await make_admin.run(bad)
    assert str(exit_.value) in ("Enter a Nepali mobile number like 98XXXXXXXX", "Enter a valid email address")


async def test_changes_are_audited_and_repeating_them_is_harmless(db, mk):
    user = await mk.user(phone="+9779841234567")
    await make_admin.run("9841234567")
    await make_admin.run("9841234567")  # nothing changed the second time
    await make_admin.run("9841234567", revoke=True)
    actions = (await db.scalars(select(AuditLog.action).order_by(AuditLog.created_at))).all()
    assert actions == ["user.admin_granted", "user.admin_revoked"]
    assert (await db.scalar(select(AuditLog))).entity_id == str(user.id)


async def test_a_disabled_account_is_flagged(mk):
    await mk.user(phone="+9779841234567", is_active=False)
    assert "disabled" in await make_admin.run("9841234567")
