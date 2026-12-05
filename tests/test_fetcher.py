"""Tests for gemini_models.fetcher."""

from __future__ import annotations

import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from gemini_models.fetcher import FetchError, fetch_models


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FetcherTests(unittest.TestCase):
    def test_pagination_and_header_auth(self) -> None:
        captured_requests: list[tuple[str, dict[str, str]]] = []
        pages = [
            {
                "models": [{"name": "models/gemini-4-carbon"}],
                "nextPageToken": "page-2-token",
            },
            {
                "models": [{"name": "models/lyria-3.5"}],
            },
        ]

        def fake_urlopen(req, timeout=30):
            captured_requests.append((req.full_url, dict(req.header_items())))
            return _FakeHTTPResponse(pages.pop(0))

        with patch("gemini_models.fetcher.urllib.request.urlopen", side_effect=fake_urlopen):
            result = fetch_models(api_key="secret-test-key", page_size=500)

        self.assertEqual([m["name"] for m in result], ["models/gemini-4-carbon", "models/lyria-3.5"])
        self.assertEqual(len(captured_requests), 2)
        first_url, first_headers = captured_requests[0]
        second_url, _ = captured_requests[1]

        self.assertNotIn("secret-test-key", first_url)
        self.assertNotIn("key=", first_url.lower())
        self.assertIn("pageSize=500", first_url)
        self.assertIn("pageToken=page-2-token", second_url)
        normalized_headers = {k.lower(): v for k, v in first_headers.items()}
        self.assertEqual(normalized_headers.get("x-goog-api-key"), "secret-test-key")

    def test_retries_on_transient_http_503(self) -> None:
        calls = 0

        def fake_urlopen(req, timeout=30):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise urllib.error.HTTPError(
                    url=req.full_url,
                    code=503,
                    msg="Service Unavailable",
                    hdrs=None,
                    fp=io.BytesIO(b"temporarily unavailable"),
                )
            return _FakeHTTPResponse({"models": [{"name": "models/gemini-2.5-pro"}]})

        with (
            patch("gemini_models.fetcher.urllib.request.urlopen", side_effect=fake_urlopen),
            patch("gemini_models.fetcher.time.sleep") as sleep_mock,
        ):
            result = fetch_models(api_key="secret-test-key", max_retries=2)

        self.assertEqual(calls, 2)
        sleep_mock.assert_called_once()
        self.assertEqual(len(result), 1)

    def test_raises_on_non_retryable_403(self) -> None:
        def fake_urlopen(req, timeout=30):
            raise urllib.error.HTTPError(
                url=req.full_url,
                code=403,
                msg="Forbidden",
                hdrs=None,
                fp=io.BytesIO(b"invalid key"),
            )

        with patch("gemini_models.fetcher.urllib.request.urlopen", side_effect=fake_urlopen):
            with self.assertRaises(FetchError):
                fetch_models(api_key="bad-key", max_retries=2)


if __name__ == "__main__":
    unittest.main()

