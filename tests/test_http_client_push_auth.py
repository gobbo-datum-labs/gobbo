"""P0.1 / P0.4: create_stamp_batch auth headers + Idempotency-Key; P0.3 repr."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gobbo.http_client import GobboClient


@pytest.fixture
def mock_session_post():
    captured: dict = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = dict(headers or {})
        captured["timeout"] = timeout
        r = MagicMock()
        r.raise_for_status = MagicMock()
        r.json.return_value = {"ok": True, "saved": 0}
        return r

    mock_session = MagicMock()
    mock_session.post.side_effect = fake_post
    return captured, mock_session


def test_create_stamp_batch_sends_bearer_and_api_key(mock_session_post):
    captured, mock_session = mock_session_post
    body = {"stamps": []}
    c = GobboClient(
        "https://api.example.com",
        bearer_token="secret-bearer",
        api_key="secret-key",
        session=mock_session,
    )
    c.create_stamp_batch(body)

    h = captured["headers"]
    assert h["Authorization"] == "Bearer secret-bearer"
    assert h["x-api-key"] == "secret-key"
    assert h["Content-Type"] == "application/json"
    assert captured["url"] == "https://api.example.com/api/stamps/push"
    assert captured["json"] == body
    assert "Idempotency-Key" in captured["headers"]
    assert len(captured["headers"]["Idempotency-Key"]) > 10


def test_create_stamp_batch_omit_idempotency(mock_session_post):
    captured, mock_session = mock_session_post
    c = GobboClient("https://api.example.com", session=mock_session)
    c.create_stamp_batch({"stamps": []}, omit_idempotency_key=True)

    assert "Idempotency-Key" not in captured["headers"]


def test_gobbo_client_repr_redacts_secrets():
    c = GobboClient(
        "https://api.example.com",
        bearer_token="ultra-secret-token",
        api_key="super-secret-api-key-xyz",
    )
    r = repr(c)
    assert "ultra-secret" not in r
    assert "super-secret-api-key" not in r
    assert "has_bearer_token=True" in r
    assert "has_api_key=True" in r
    assert "https://api.example.com" in r


def test_create_stamp_batch_no_auth_still_has_content_type(mock_session_post):
    captured, mock_session = mock_session_post
    c = GobboClient("https://api.example.com", session=mock_session)
    c.create_stamp_batch({"stamps": []})

    assert captured["headers"]["Content-Type"] == "application/json"
    assert "Authorization" not in captured["headers"]
    assert "x-api-key" not in captured["headers"]
