"""Live Gemini API model list fetcher with pagination and retries."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models"
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    """Raised when fetching models from the Gemini API fails."""


def _build_request_url(endpoint: str, page_size: int, page_token: str | None) -> str:
    parsed = urllib.parse.urlsplit(endpoint)
    query_items = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    # Never include API keys in URL query strings; filter out any accidental key param.
    filtered = [(k, v) for k, v in query_items if k.lower() not in {"key", "pagesize", "pagetoken"}]
    filtered.append(("pageSize", str(page_size)))
    if page_token:
        filtered.append(("pageToken", page_token))
    new_query = urllib.parse.urlencode(filtered)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


def _request_json(url: str, api_key: str, timeout: int, max_retries: int) -> dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "x-goog-api-key": api_key,
        "User-Agent": "gemini-models-catalog/1.0",
    }

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_bytes = resp.read()
            payload = json.loads(raw_bytes.decode("utf-8"))
            if not isinstance(payload, dict):
                raise FetchError("Gemini API response must be a JSON object.")
            return payload
        except urllib.error.HTTPError as exc:
            body_preview = ""
            try:
                body_preview = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                body_preview = ""
            finally:
                exc.close()
            last_error = FetchError(f"HTTP {exc.code} from {url}: {body_preview}")
            if exc.code not in RETRYABLE_HTTP_CODES or attempt >= max_retries:
                raise last_error from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = FetchError(f"Request error for {url}: {exc}")
            if attempt >= max_retries:
                raise last_error from exc

        backoff_seconds = min(2**attempt, 8)
        time.sleep(backoff_seconds)

    raise FetchError(f"Failed to fetch {url}: {last_error}")


def fetch_models(
    api_key: str,
    endpoint: str = DEFAULT_ENDPOINT,
    page_size: int = 1000,
    timeout: int = 30,
    max_retries: int = 3,
) -> list[dict[str, Any]]:
    """Fetch all models from the Gemini API using pageToken pagination."""
    if not api_key or not api_key.strip():
        raise ValueError("GEMINI_API_KEY must be provided and non-empty.")
    if page_size <= 0 or page_size > 1000:
        raise ValueError("page_size must be between 1 and 1000.")

    models: list[dict[str, Any]] = []
    seen_tokens: set[str] = set()
    page_token: str | None = None

    while True:
        url = _build_request_url(endpoint, page_size=page_size, page_token=page_token)
        payload = _request_json(url, api_key=api_key.strip(), timeout=timeout, max_retries=max_retries)
        page_models = payload.get("models", [])
        if not isinstance(page_models, list):
            raise FetchError("Expected 'models' to be a list in Gemini API response.")
        for item in page_models:
            if isinstance(item, dict):
                models.append(item)

        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        if next_token in seen_tokens:
            raise FetchError("Detected repeating nextPageToken during pagination.")
        seen_tokens.add(next_token)
        page_token = str(next_token)

    return models


def load_models_from_file(path: Path | str) -> list[dict[str, Any]]:
    """Load raw Gemini API model objects from a local JSON file (for offline/test runs)."""
    file_path = Path(path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("models"), list):
        return [item for item in data["models"] if isinstance(item, dict)]
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    raise ValueError(f"Unsupported models JSON format in {file_path}")
