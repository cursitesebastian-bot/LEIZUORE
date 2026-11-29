"""Permission matrix for app/deps.py, exercised through a tiny test-only router."""

import uuid

import pytest
from fastapi import APIRouter, Depends
from sqlalchemy import delete

from app.deps import (
    HostAccess,
    ListingAccess,
    get_current_user,
    get_optional_user,
    require_admin,
    require_host_role,
    require_listing_role,
)
from app.models import HostMember, HostRole, ListingStatus, User, UserRole, utcnow


@pytest.fixture
def perm_app(app):
    """/_t routes, one per dependency flavour. Each returns who got in and with which role."""
    router = APIRouter(prefix="/_t")

    def who(access: HostAccess) -> dict:
        body = {"user": str(access.user.id), "host": str(access.host.id), "role": access.member_role.value}
        if isinstance(access, ListingAccess):
            body["listing"] = str(access.listing.id)
        return body

    @router.get("/hosts/{host_id}/owner-only")
    async def host_owner_only(access: HostAccess = Depends(require_host_role())):
        return who(access)

    @router.get("/hosts/{host_id}/staff-ok")
    async def host_staff_ok(access: HostAccess = Depends(require_host_role(HostRole.staff))):
        return who(access)

    @router.get("/hosts/{host_id}/explicit-both")
    async def host_explicit_both(access: HostAccess = Depends(require_host_role(HostRole.owner, HostRole.staff))):
        return who(access)

    @router.get("/listings/{listing_id}/owner-only")
    async def listing_owner_only(access: ListingAccess = Depends(require_listing_role())):
        return who(access)

    @router.get("/listings/{listing_id}/staff-ok")
    async def listing_staff_ok(access: ListingAccess = Depends(require_listing_role(HostRole.staff))):
        return who(access)

    @router.get("/host/listings/{id}/owner-only")
    async def by_id_owner_only(access: ListingAccess = Depends(require_listing_role(param="id"))):
        return who(access)

    @router.get("/host/listings/{id}/staff-ok")
    async def by_id_staff_ok(access: ListingAccess = Depends(require_listing_role(HostRole.staff, param="id"))):
        return who(access)

    @router.get("/admin")
    async def admin_only(admin: User = Depends(require_admin)):
        return {"admin": str(admin.id)}

    @router.get("/me")
    async def any_user(user: User = Depends(get_current_user)):
        return {"user": str(user.id)}

    @router.get("/maybe-me")
    async def maybe_user(user: User | None = Depends(get_optional_user)):
        return {"user": str(user.id) if user else None}

    app.include_router(router)
    return app


@pytest.fixture
async def world(mk):
    """Host A (owner, staff, a listing), host B (its own owner and listing), plus an outsider and an admin."""
    owner_a, staff_a = await mk.user(), await mk.user()
    host_a = await mk.host(owner_a, name="Host A")
    await mk.member(host_a, staff_a, HostRole.staff)
    owner_b = await mk.user()
    host_b = await mk.host(owner_b, name="Host B")
    return {
        "owner": owner_a,
        "staff": staff_a,
        "outsider": await mk.user(),
        "admin": await mk.admin(),
        "owner_b": owner_b,
        "host": host_a,
        "host_b": host_b,
        "listing": await mk.listing(host_a),
        "listing_b": await mk.listing(host_b),
    }


async def get(client, auth, path, user=None):
    return await client.get(f"/_t{path}", headers=auth(user) if user else {})


# ------------------------------------------------------------ users and admins
async def test_anonymous_callers_get_401_everywhere(perm_app, client, auth, world):
    host, listing = world["host"].id, world["listing"].id
    for path in (
        f"/hosts/{host}/owner-only",
        f"/hosts/{host}/staff-ok",
        f"/listings/{listing}/owner-only",
        f"/host/listings/{listing}/staff-ok",
        "/admin",
        "/me",
    ):
        r = await get(client, auth, path)
        assert r.status_code == 401, path
        assert r.json()["error"]["code"] == "unauthorized"


async def test_only_admins_pass_require_admin(perm_app, client, auth, world, mk):
    assert (await get(client, auth, "/admin", world["admin"])).status_code == 200
    for who in ("owner", "staff", "outsider"):
        r = await get(client, auth, "/admin", world[who])
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden", who
    inactive_admin = await mk.admin(is_active=False)
    r = await get(client, auth, "/admin", inactive_admin)
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


async def test_optional_user(perm_app, client, auth, world):
    assert (await get(client, auth, "/maybe-me")).json() == {"user": None}
    assert (await get(client, auth, "/maybe-me", world["owner"])).json() == {"user": str(world["owner"].id)}
    r = await client.get("/_t/maybe-me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401  # a token that is sent must be valid, so the client refreshes it


async def test_roles_are_read_from_the_database_not_the_token(perm_app, client, auth, world, db):
    headers = auth(world["admin"])
    assert (await client.get("/_t/admin", headers=headers)).status_code == 200
    world["admin"].role = UserRole.attendee  # demoted after the token was issued
    await db.commit()
    assert (await client.get("/_t/admin", headers=headers)).status_code == 403

    owner_headers = auth(world["owner"])
    url = f"/_t/hosts/{world['host'].id}/owner-only"
    assert (await client.get(url, headers=owner_headers)).status_code == 200
    world["owner"].is_active = False  # banned
    await db.commit()
    assert (await client.get(url, headers=owner_headers)).status_code == 403


async def test_membership_changes_apply_immediately(perm_app, client, auth, world, db):
    url = f"/_t/hosts/{world['host'].id}/staff-ok"
    assert (await client.get(url, headers=auth(world["staff"]))).status_code == 200
    await db.execute(delete(HostMember).where(HostMember.user_id == world["staff"].id))
    await db.commit()
    assert (await client.get(url, headers=auth(world["staff"]))).status_code == 404


async def test_deleted_account_is_a_401(perm_app, client, auth, world, db):
    world["outsider"].deleted_at = utcnow()
    world["outsider"].is_active = False
    await db.commit()
    r = await get(client, auth, "/me", world["outsider"])
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


# ------------------------------------------------------------ host-level
HOST_CASES = [
    # (route, who, expected status)
    ("owner-only", "owner", 200),
    ("owner-only", "staff", 403),
    ("owner-only", "outsider", 404),
    ("owner-only", "owner_b", 404),  # owner of ANOTHER host
    ("owner-only", "admin", 404),  # admins are not automatically hosts
    ("staff-ok", "owner", 200),
    ("staff-ok", "staff", 200),
    ("staff-ok", "outsider", 404),
    ("staff-ok", "owner_b", 404),
    ("staff-ok", "admin", 404),
    ("explicit-both", "owner", 200),
    ("explicit-both", "staff", 200),
    ("explicit-both", "outsider", 404),
]


@pytest.mark.parametrize("route, who, status", HOST_CASES)
async def test_host_permission_matrix(perm_app, client, auth, world, route, who, status):
    r = await get(client, auth, f"/hosts/{world['host'].id}/{route}", world[who])
    assert r.status_code == status, r.text
    if status == 200:
        body = r.json()
        assert body["host"] == str(world["host"].id) and body["user"] == str(world[who].id)
        assert body["role"] == ("owner" if who == "owner" else "staff")
    elif status == 403:
        assert r.json()["error"]["code"] == "forbidden"
    else:
        assert r.json()["error"]["code"] == "not_found"


async def test_an_admin_who_is_also_a_member_gets_member_access(perm_app, client, auth, world, mk):
    await mk.member(world["host"], world["admin"], HostRole.staff)
    assert (await get(client, auth, f"/hosts/{world['host'].id}/staff-ok", world["admin"])).status_code == 200
    assert (await get(client, auth, f"/hosts/{world['host'].id}/owner-only", world["admin"])).status_code == 403


async def test_an_unknown_host_looks_exactly_like_someone_elses_host(perm_app, client, auth, world):
    someone_elses = await get(client, auth, f"/hosts/{world['host_b'].id}/owner-only", world["owner"])
    unknown = await get(client, auth, f"/hosts/{uuid.uuid4()}/owner-only", world["owner"])
    assert someone_elses.status_code == unknown.status_code == 404
    assert someone_elses.json() == unknown.json()


async def test_an_inactive_member_is_blocked(perm_app, client, auth, world, db):
    world["owner"].is_active = False
    await db.commit()
    r = await get(client, auth, f"/hosts/{world['host'].id}/owner-only", world["owner"])
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


async def test_a_malformed_host_id_is_a_validation_error(perm_app, client, auth, world):
    r = await get(client, auth, "/hosts/not-a-uuid/owner-only", world["owner"])
    assert r.status_code == 422


# ------------------------------------------------------------ listing-level
LISTING_ROUTES = [
    ("/listings/{id}/owner-only", "/listings/{id}/staff-ok"),
    ("/host/listings/{id}/owner-only", "/host/listings/{id}/staff-ok"),  # param="id"
]


@pytest.mark.parametrize("owner_route, staff_route", LISTING_ROUTES)
@pytest.mark.parametrize(
    "who, owner_status, staff_status",
    [
        ("owner", 200, 200),
        ("staff", 403, 200),
        ("outsider", 404, 404),
        ("owner_b", 404, 404),  # owner of another host does not see this host's listing
        ("admin", 404, 404),
    ],
)
async def test_listing_permission_matrix(
    perm_app, client, auth, world, owner_route, staff_route, who, owner_status, staff_status
):
    listing_id = world["listing"].id
    r = await get(client, auth, owner_route.format(id=listing_id), world[who])
    assert r.status_code == owner_status, r.text
    r = await get(client, auth, staff_route.format(id=listing_id), world[who])
    assert r.status_code == staff_status, r.text
    if staff_status == 200:
        body = r.json()
        assert body["listing"] == str(listing_id) and body["host"] == str(world["host"].id)


async def test_the_host_is_derived_from_the_listing(perm_app, client, auth, world):
    r = await get(client, auth, f"/listings/{world['listing_b'].id}/owner-only", world["owner_b"])
    assert r.status_code == 200 and r.json()["host"] == str(world["host_b"].id)


async def test_deleted_listings_are_404_even_for_their_owner(perm_app, client, auth, world, db):
    world["listing"].status = ListingStatus.deleted
    await db.commit()
    for path in ("/listings/{id}/owner-only", "/listings/{id}/staff-ok", "/host/listings/{id}/staff-ok"):
        r = await get(client, auth, path.format(id=world["listing"].id), world["owner"])
        assert r.status_code == 404, path


@pytest.mark.parametrize(
    "status",
    [s for s in ListingStatus if s != ListingStatus.deleted],
)
async def test_members_reach_listings_in_every_state_except_deleted(perm_app, client, auth, world, mk, status):
    listing = await mk.listing(world["host"], status=status)
    r = await get(client, auth, f"/listings/{listing.id}/staff-ok", world["staff"])
    assert r.status_code == 200


async def test_an_unknown_listing_looks_like_someone_elses_listing(perm_app, client, auth, world):
    someone_elses = await get(client, auth, f"/listings/{world['listing_b'].id}/owner-only", world["owner"])
    unknown = await get(client, auth, f"/listings/{uuid.uuid4()}/owner-only", world["owner"])
    assert someone_elses.status_code == unknown.status_code == 404
    assert someone_elses.json() == unknown.json()


async def test_inactive_member_cannot_reach_listings(perm_app, client, auth, world, db):
    world["staff"].is_active = False
    await db.commit()
    r = await get(client, auth, f"/listings/{world['listing'].id}/staff-ok", world["staff"])
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_disabled"


async def test_resolve_listing_access_works_without_a_path_parameter(world, db):
    from app.deps import resolve_listing_access
    from app.errors import AppError

    access = await resolve_listing_access(db, world["staff"], world["listing"].id, HostRole.staff)
    assert access.listing.id == world["listing"].id and access.member_role == HostRole.staff
    with pytest.raises(AppError) as forbidden:
        await resolve_listing_access(db, world["staff"], world["listing"].id)
    assert forbidden.value.status_code == 403
    with pytest.raises(AppError) as missing:
        await resolve_listing_access(db, world["outsider"], world["listing"].id, HostRole.staff)
    assert missing.value.status_code == 404


async def test_openapi_documents_the_path_parameters_of_the_dependencies(perm_app):
    paths = perm_app.openapi()["paths"]
    for path in ("/_t/hosts/{host_id}/owner-only", "/_t/listings/{listing_id}/owner-only", "/_t/host/listings/{id}/staff-ok"):
        names = [p["name"] for p in paths[path]["get"]["parameters"] if p["in"] == "path"]
        assert names == [path.split("{")[1].split("}")[0]]
