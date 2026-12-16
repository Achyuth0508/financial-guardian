from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import get_settings
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_access_token, decode_access_token


def test_password_hash_roundtrip():
    h = hash_password("s3cret")
    assert h.startswith("$argon2id$")
    assert verify_password("s3cret", h)
    assert not verify_password("wrong", h)
    assert not verify_password("anything", None)


def test_token_roundtrip():
    claims = decode_access_token(create_access_token(7, "analyst"))
    assert claims["sub"] == "7" and claims["role"] == "analyst"


def test_tampered_token_rejected():
    token = create_access_token(7, "analyst")
    forged = jwt.encode({"sub": "1", "role": "admin", "exp": datetime.now(UTC) + timedelta(hours=1)},
                        "a-different-secret-that-is-long-enough!!", algorithm="HS256")
    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(forged)
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token[:-2] + "xx")


def test_expired_token_rejected():
    s = get_settings()
    expired = jwt.encode({"sub": "7", "exp": datetime.now(UTC) - timedelta(seconds=1)}, s.jwt_secret, algorithm="HS256")
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired)


def test_alg_none_rejected():
    unsigned = jwt.encode({"sub": "1", "exp": datetime.now(UTC) + timedelta(hours=1)}, None, algorithm="none")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(unsigned)
