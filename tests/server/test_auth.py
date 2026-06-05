# tests/server/test_auth.py
import pytest
from fastapi import HTTPException

from alte_server.auth import require_token


def test_require_token_accepts_valid(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    assert require_token("Bearer secret") is None


def test_require_token_rejects_missing(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    with pytest.raises(HTTPException) as exc:
        require_token(None)
    assert exc.value.status_code == 401


def test_require_token_rejects_wrong(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    with pytest.raises(HTTPException) as exc:
        require_token("Bearer nope")
    assert exc.value.status_code == 401
