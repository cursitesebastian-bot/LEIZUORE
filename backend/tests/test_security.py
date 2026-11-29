import hashlib
import uuid

import jwt
import pytest

from app import security
from app.config import get_settings
from app.errors import AppError
from app.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    derive_ticket_token,
    hash_otp,
    hash_ticket_token,
    is_ticket_token,
    new_ticket_credentials,
)


# ------------------------------------------------------------ JWT
def test_access_and_refresh_tokens_carry_their_type_and_ttl():
    user_id = uuid.uuid4()
    access, expires_in = create_access_token(user_id)
    refresh, jti, ttl = create_refresh_token(user_id)
    assert expires_in == 15 * 60 and ttl == 30 * 24 * 3600
    assert decode_token(access, "access")["sub"] == str(user_id)
    claims = decode_token(refresh, "refresh")
    assert claims["jti"] == jti and claims["sub"] == str(user_id)
    for token, wrong in ((access, "refresh"), (refresh, "access")):
        with pytest.raises(AppError) as error:
            decode_token(token, wrong)
        assert error.value.status_code == 401


def forged(**claims) -> str:
    base = {"sub": str(uuid.uuid4()), "typ": "access", "jti": "abc"}
    return jwt.encode({**base, **claims}, get_settings().jwt_secret, algorithm="HS256")


@pytest.mark.parametrize(
    "token",
    [
        forged(sub="not-a-uuid"),
        forged(sub=None),
        forged(jti=""),
        jwt.encode({"typ": "access", "jti": "x"}, get_settings().jwt_secret, algorithm="HS256"),  # no subject
        jwt.encode(
            {"sub": str(uuid.uuid4()), "typ": "access", "jti": "x"}, "another-secret-another-secret-123", algorithm="HS256"
        ),
        forged() + "tampered",
    ],
)
def test_malformed_or_foreign_tokens_are_a_401_never_a_500(token):
    with pytest.raises(AppError) as error:
        decode_token(token, "access")
    assert error.value.status_code == 401


def test_otp_hashes_are_bound_to_what_they_were_issued_for():
    assert hash_otp("+9779841234567", "123456") == hash_otp("+9779841234567", "123456")
    assert hash_otp("+9779841234567", "123456") != hash_otp("+9779841234567", "123457")
    assert hash_otp("+9779841234567", "123456") != hash_otp("link:someone:+9779841234567", "123456")
    assert "123456" not in hash_otp("x", "123456")


# ------------------------------------------------------------ ticket tokens
def test_a_ticket_token_can_be_derived_again_from_the_stored_nonce():
    ticket_id = uuid.uuid4()
    nonce, token_hash = new_ticket_credentials(ticket_id)
    token = derive_ticket_token(ticket_id, nonce)
    assert token.startswith("Z1.") and is_ticket_token(token) and len(token) == 46
    assert hash_ticket_token(token) == token_hash and len(token_hash) == 64
    assert len(nonce) == 32 and int(nonce, 16) >= 0


def test_ticket_tokens_are_unique_and_bound_to_ticket_nonce_and_secret(monkeypatch):
    first, other = uuid.uuid4(), uuid.uuid4()
    nonce_a, hash_a = new_ticket_credentials(first)
    nonce_b, hash_b = new_ticket_credentials(first)
    assert nonce_a != nonce_b and hash_a != hash_b  # the same ticket id twice still differs
    token = derive_ticket_token(first, nonce_a)
    assert derive_ticket_token(other, nonce_a) != token
    assert derive_ticket_token(first, nonce_b) != token
    monkeypatch.setattr(get_settings(), "qr_secret", "a-different-qr-secret-a-different-one")
    assert derive_ticket_token(first, nonce_a) != token  # without QR_SECRET a token cannot be forged


@pytest.mark.parametrize(
    "value",
    ["", "Z1.", "Z1.short", "ZQ1.abc.def", "z1." + "A" * 43, "Z1." + "A" * 44, "Z1." + "A" * 42 + "!", " Z1." + "A" * 43],
)
def test_malformed_scan_input_never_reaches_the_database(value):
    assert not is_ticket_token(value)


def test_the_stored_hash_is_plain_sha256_of_the_token():
    assert hash_ticket_token("Z1.abc") == hashlib.sha256(b"Z1.abc").hexdigest()
    assert security.TICKET_TOKEN_PREFIX == "Z1."
