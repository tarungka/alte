# src/alte_server/auth.py
import secrets

from fastapi import Header, HTTPException

from alte_server.config import get_settings


def _expected_token() -> str:
    return get_settings().alte_token


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = _expected_token()
    prefix = "Bearer "
    if not authorization or not authorization.startswith(prefix):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    provided = authorization[len(prefix):]
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid token")
    return None
