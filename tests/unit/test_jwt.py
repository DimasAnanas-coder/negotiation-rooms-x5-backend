from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.core.exceptions import InvalidAccessTokenError, TokenConfigurationError
from app.core.security import JWT_ALGORITHM, create_access_token, decode_access_token


@pytest.fixture
def jwt_key(monkeypatch):
    key = "test-jwt-signing-key-with-at-least-sixty-four-bytes-for-tests-only"
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr(key))
    return key


@pytest.fixture
def claims():
    now = datetime.now(timezone.utc)
    return {
        "sub": "42",
        "iat": now - timedelta(minutes=1),
        "exp": now + timedelta(minutes=30),
    }


def test_decode_valid_access_token(jwt_key):
    assert decode_access_token(create_access_token(42)) == 42


def test_expired_token_is_rejected(jwt_key, claims):
    claims["exp"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    token = jwt.encode(claims, jwt_key, algorithm=JWT_ALGORITHM)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token)


def test_token_signed_with_wrong_key_is_rejected(jwt_key, claims):
    other_key = "another-signing-key-with-at-least-32-bytes-for-tests"
    token = jwt.encode(claims, other_key, algorithm=JWT_ALGORITHM)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token)


def test_token_with_wrong_algorithm_is_rejected(jwt_key, claims):
    token = jwt.encode(claims, jwt_key, algorithm="HS384")

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token)


@pytest.mark.parametrize("missing_claim", ["sub", "iat", "exp"])
def test_missing_required_claim_is_rejected(jwt_key, claims, missing_claim):
    del claims[missing_claim]
    token = jwt.encode(claims, jwt_key, algorithm=JWT_ALGORITHM)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token)


@pytest.mark.parametrize("subject", ["", "abc", "0", "-1", "001", "2147483648", 42])
def test_invalid_subject_is_rejected(jwt_key, claims, subject):
    claims["sub"] = subject
    token = jwt.encode(claims, jwt_key, algorithm=JWT_ALGORITHM)

    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(token)


def test_malformed_token_is_rejected(jwt_key):
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token("not-a-jwt")


def test_unconfigured_key_raises_configuration_error(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr(""))

    with pytest.raises(TokenConfigurationError):
        decode_access_token("not-a-jwt")
