import io
from pathlib import Path

from PIL import Image

from app.config import get_settings


def png(size=(64, 48), color="red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


async def upload(client, headers, data: bytes, kind: str, content_type="image/png"):
    return await client.post(
        "/api/v1/uploads/image", params={"kind": kind}, files={"file": ("photo.png", data, content_type)}, headers=headers
    )


async def test_uploading_requires_sign_in(client):
    r = await upload(client, {}, png(), "cover")
    assert r.status_code == 401


async def test_a_cover_is_cropped_to_16_by_10_stored_publicly_and_served(client, mk, auth):
    r = await upload(client, auth(await mk.user()), png((400, 400)), "cover")
    assert r.status_code == 201
    body = r.json()
    assert body["key"].startswith("public/cover/") and body["key"].endswith(".webp")
    path = body["url"].removeprefix(get_settings().api_public_url)
    assert path == f"/uploads/{body['key']}"
    served = await client.get(path)
    assert served.status_code == 200 and served.headers["content-type"] == "image/webp"
    image = Image.open(io.BytesIO(served.content))
    assert image.format == "WEBP" and image.size == (1600, 1000)


async def test_a_menu_photo_is_public_like_a_gallery_image(client, mk, auth):
    r = await upload(client, auth(await mk.user()), png((3000, 2000)), "menu")
    assert r.status_code == 201 and r.json()["key"].startswith("public/menu/")
    served = await client.get(r.json()["url"].removeprefix(get_settings().api_public_url))
    assert max(Image.open(io.BytesIO(served.content)).size) == 1600


async def test_a_verification_document_is_private(client, mk, auth):
    r = await upload(client, auth(await mk.user()), png(), "document")
    assert r.status_code == 201
    body = r.json()
    assert body["url"] is None and body["key"].startswith("private/document/")
    stored = Path(get_settings().local_upload_dir) / body["key"]
    assert stored.exists()
    assert (await client.get(f"/uploads/{body['key']}")).status_code == 404  # nothing serves private/
    assert (await client.get(f"/uploads/public/../{body['key']}")).status_code == 404


async def test_files_that_are_not_images_are_refused_in_plain_words(client, mk, auth):
    r = await upload(client, auth(await mk.user()), b"%PDF-1.4 not an image", "cover", "application/pdf")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "image_invalid"
    assert "could not read" in r.json()["error"]["message"]


async def test_images_over_5_mb_are_refused(client, mk, auth):
    r = await upload(client, auth(await mk.user()), b"\x00" * (5 * 1024 * 1024 + 10), "gallery")
    assert r.status_code == 400 and r.json()["error"]["code"] == "image_too_large"


async def test_an_unknown_kind_is_a_validation_error(client, mk, auth):
    r = await upload(client, auth(await mk.user()), png(), "banner")
    assert r.status_code == 422


async def test_uploads_are_limited_to_30_per_10_minutes_per_user_not_per_address(client, mk, auth):
    alice, bob = await mk.user(), await mk.user()
    for _ in range(30):
        assert (await upload(client, auth(alice), png((8, 8)), "gallery")).status_code == 201
    r = await upload(client, auth(alice), png((8, 8)), "gallery")
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"
    # Same network address, different person: unaffected (mobile networks share addresses).
    assert (await upload(client, auth(bob), png((8, 8)), "gallery")).status_code == 201
