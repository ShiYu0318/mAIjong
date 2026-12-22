"""Password hashing and JWT tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from backend.config import get_settings

ALGORITHM = "HS256"
WS_TOKEN_TTL = timedelta(hours=12)


def _secret(password: str) -> bytes:
    """bcrypt reads 72 bytes; version 5 refuses longer input instead of ignoring the rest."""
    return password.encode()[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_secret(password), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    return bcrypt.checkpw(_secret(password), hashed.encode())


def _encode(claims: dict[str, Any], ttl: timedelta) -> str:
    now = datetime.now(UTC)
    payload = {**claims, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, get_settings().secret_key, algorithm=ALGORITHM)


def create_access_token(user_id: str, guest: bool = False) -> str:
    """The token is a guest's only key to the account, so it lasts much longer."""
    s = get_settings()
    if guest:
        return _encode({"sub": user_id, "kind": "access", "guest": True},
                       timedelta(hours=s.guest_token_ttl_hours))
    return _encode({"sub": user_id, "kind": "access"}, timedelta(hours=s.token_ttl_hours))


def outlived_upgrade(claims: dict[str, Any]) -> bool:
    """A long-lived guest token still around after the account got a password: from then on
    it only counts for as long as a registered player's token would."""
    age = datetime.now(UTC).timestamp() - float(claims["iat"])
    return bool(claims.get("guest")) and age > get_settings().token_ttl_hours * 3600


def create_ws_token(room_id: str, seat: int, user_id: str | None, name: str, nonce: str) -> str:
    """`nonce` ties the token to one stay in the seat: after leaving, it opens nothing."""
    return _encode(
        {"sub": user_id or "", "kind": "ws", "room": room_id, "seat": seat, "name": name,
         "nonce": nonce},
        WS_TOKEN_TTL,
    )


class TokenError(ValueError):
    pass


def decode_token(token: str, kind: str) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(
            token, get_settings().secret_key, algorithms=[ALGORITHM]
        )
    except jwt.PyJWTError as e:
        raise TokenError(str(e)) from e
    if claims.get("kind") != kind:
        raise TokenError("wrong token kind")
    return claims


QUIZ_TOKEN_TTL = timedelta(hours=2)


def create_quiz_token(seed: int, step: int, seat: int) -> str:
    return _encode({"kind": "quiz", "seed": seed, "step": step, "seat": seat}, QUIZ_TOKEN_TTL)
