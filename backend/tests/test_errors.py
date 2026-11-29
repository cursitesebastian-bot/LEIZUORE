import pytest
from fastapi import APIRouter, Query
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from app.errors import AppError, bad_request, conflict, forbidden, not_found, unauthorized


class Body(BaseModel):
    title: str = Field(min_length=3, max_length=10)
    seats: int = Field(ge=1, le=50)


@pytest.fixture
def probe(app):
    """/_t routes that fail in different ways."""
    router = APIRouter(prefix="/_t")

    @router.post("/body")
    async def body(item: Body):
        return item

    @router.get("/query")
    async def query(limit: int = Query(ge=1, le=50), offset: int = 0):
        return {"limit": limit}

    @router.get("/app-error")
    async def app_error():
        raise AppError(418, "teapot", "I am a teapot.", {"brew": ["tea"]}, headers={"X-Brew": "tea"})

    @router.get("/helpers/{kind}")
    async def helpers(kind: str):
        raise {
            "bad": bad_request("bad_thing", "That is not right."),
            "unauthorized": unauthorized(),
            "forbidden": forbidden(),
            "not_found": not_found("Listing"),
            "conflict": conflict("sold_out", "Sold out.", {"remaining": 0}),
        }[kind]

    @router.get("/boom")
    async def boom():
        raise RuntimeError("secret internal detail")

    app.include_router(router)
    return app


def shape(response):
    body = response.json()
    assert list(body) == ["error"] and set(body["error"]) == {"code", "message", "details"}
    return body["error"]


async def test_unknown_routes_and_wrong_methods_use_the_error_format(probe, client):
    r = await client.get("/api/v1/nothing-here")
    assert r.status_code == 404 and shape(r)["code"] == "not_found" and shape(r)["details"] is None
    r = await client.post("/healthz")
    assert r.status_code == 405 and shape(r)["code"] == "method_not_allowed"


@pytest.mark.parametrize(
    "kind, status, code, message",
    [
        ("bad", 400, "bad_thing", "That is not right."),
        ("unauthorized", 401, "unauthorized", "Please sign in to continue."),
        ("forbidden", 403, "forbidden", "You don't have permission to do that."),
        ("not_found", 404, "not_found", "Listing was not found."),
        ("conflict", 409, "sold_out", "Sold out."),
    ],
)
async def test_error_helpers(probe, client, kind, status, code, message):
    r = await client.get(f"/_t/helpers/{kind}")
    assert r.status_code == status
    assert (shape(r)["code"], shape(r)["message"]) == (code, message)
    if kind == "conflict":
        assert shape(r)["details"] == {"remaining": 0}
    if kind == "unauthorized":
        assert r.headers["WWW-Authenticate"] == "Bearer"


async def test_app_errors_carry_details_and_headers(probe, client):
    r = await client.get("/_t/app-error")
    assert r.status_code == 418 and r.headers["X-Brew"] == "tea"
    assert shape(r) == {"code": "teapot", "message": "I am a teapot.", "details": {"brew": ["tea"]}}


async def test_validation_errors_are_422_with_a_field_and_a_plain_sentence_each(probe, client):
    r = await client.post("/_t/body", json={"title": "ab", "seats": 99})
    assert r.status_code == 422
    error = shape(r)
    assert error["code"] == "validation_error"
    assert error["details"] == [
        {"field": "title", "message": "title needs at least 3 characters"},
        {"field": "seats", "message": "seats is too large"},
    ]
    assert error["message"] == "title needs at least 3 characters"  # the first problem


async def test_missing_fields_and_bad_bodies(probe, client):
    r = await client.post("/_t/body", json={})
    assert {d["field"]: d["message"] for d in shape(r)["details"]} == {"title": "title is required", "seats": "seats is required"}
    r = await client.post("/_t/body", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and shape(r)["code"] == "validation_error"


async def test_query_parameters_are_named_without_the_location_prefix(probe, client):
    assert (await client.get("/_t/query?limit=5")).status_code == 200
    r = await client.get("/_t/query?limit=0")
    assert shape(r)["details"] == [{"field": "limit", "message": "limit is too small"}]
    r = await client.get("/_t/query")
    assert shape(r)["details"] == [{"field": "limit", "message": "limit is required"}]


async def test_unexpected_exceptions_become_a_generic_500_that_leaks_nothing(probe):
    async with AsyncClient(transport=ASGITransport(app=probe, raise_app_exceptions=False), base_url="http://test") as client:
        r = await client.get("/_t/boom")
    assert r.status_code == 500
    assert shape(r) == {"code": "internal_error", "message": "Something went wrong on our side. Please try again.", "details": None}
    assert "secret" not in r.text
