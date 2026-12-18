# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""P0.1 / P0.4: create_stamp_batch auth headers + Idempotency-Key; P0.3 repr.

Stdlib ``unittest``; requires the ``http`` extra (``requests``) and skips
when it is not installed.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

try:
    from gobbo.http_client import GobboClient

    HAS_HTTP = True
except ImportError:  # requests not installed
    HAS_HTTP = False


def _mock_session_post():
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


@unittest.skipUnless(HAS_HTTP, 'requests not installed (pip install "gobbo[http]")')
class TestHttpClientPushAuth(unittest.TestCase):
    def test_create_stamp_batch_sends_bearer_and_api_key(self):
        captured, mock_session = _mock_session_post()
        body = {"stamps": []}
        c = GobboClient(
            "https://api.example.com",
            bearer_token="secret-bearer",
            api_key="secret-key",
            session=mock_session,
        )
        c.create_stamp_batch(body)

        h = captured["headers"]
        self.assertEqual(h["Authorization"], "Bearer secret-bearer")
        self.assertEqual(h["x-api-key"], "secret-key")
        self.assertEqual(h["Content-Type"], "application/json")
        self.assertEqual(captured["url"], "https://api.example.com/api/stamps/push")
        self.assertEqual(captured["json"], body)
        self.assertIn("Idempotency-Key", captured["headers"])
        self.assertGreater(len(captured["headers"]["Idempotency-Key"]), 10)

    def test_create_stamp_batch_omit_idempotency(self):
        captured, mock_session = _mock_session_post()
        c = GobboClient("https://api.example.com", session=mock_session)
        c.create_stamp_batch({"stamps": []}, omit_idempotency_key=True)

        self.assertNotIn("Idempotency-Key", captured["headers"])

    def test_gobbo_client_repr_redacts_secrets(self):
        c = GobboClient(
            "https://api.example.com",
            bearer_token="ultra-secret-token",
            api_key="super-secret-api-key-xyz",
        )
        r = repr(c)
        self.assertNotIn("ultra-secret", r)
        self.assertNotIn("super-secret-api-key", r)
        self.assertIn("has_bearer_token=True", r)
        self.assertIn("has_api_key=True", r)
        self.assertIn("https://api.example.com", r)

    def test_create_stamp_batch_no_auth_still_has_content_type(self):
        captured, mock_session = _mock_session_post()
        c = GobboClient("https://api.example.com", session=mock_session)
        c.create_stamp_batch({"stamps": []})

        self.assertEqual(captured["headers"]["Content-Type"], "application/json")
        self.assertNotIn("Authorization", captured["headers"])
        self.assertNotIn("x-api-key", captured["headers"])


if __name__ == "__main__":
    unittest.main()
