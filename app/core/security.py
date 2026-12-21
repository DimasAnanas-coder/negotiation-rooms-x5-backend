from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.core.exceptions import InvalidAccessTokenError, TokenConfigurationError

password_hasher = PasswordHash((Argon2Hasher(),))
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except PwdlibError:
        return False


def get_jwt_secret_key() -> str:
    secret_key = settings.jwt_secret_key.get_secret_value()
    if len(secret_key.encode("utf-8")) < 32:
        raise TokenConfigurationError("JWT_SECRET_KEY must contain at least 32 bytes")
    return secret_key


def create_access_token(user_id: int) -> str:
    secret_key = get_jwt_secret_key()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> int:
    secret_key = get_jwt_secret_key()

    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        subject = payload["sub"]
        user_id = int(subject)
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError) as error:
        raise InvalidAccessTokenError() from error

    # User IDs are positive PostgreSQL INTEGER values.
    if str(user_id) != subject or not 1 <= user_id <= 2**31 - 1:
        raise InvalidAccessTokenError()

    return user_id
