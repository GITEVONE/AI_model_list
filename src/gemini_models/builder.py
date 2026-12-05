"""Catalog payload builders, content hashing, and GitHub Pages assembly."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import ALL_CATEGORIES, PRIMARY_CATEGORIES
from .fetcher import DEFAULT_ENDPOINT

SCHEMA_VERSION = "1.0.0"


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def compute_content_hash(payload: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash ignoring volatile timestamp and hash fields."""
    clone = {k: v for k, v in payload.items() if k not in {"generatedAt", "contentHash"}}
    canonical = json.dumps(clone, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_catalog(
    category_entries: dict[str, dict[str, Any]],
    total_fetched_models: int,
    endpoint: str = DEFAULT_ENDPOINT,
    repository: str | None = None,
    sync_status: str = "synced",
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build the full models.json catalog dictionary."""
    recommended_models = {
        cat: category_entries[cat]["recommendation"]["activeModel"]
        for cat in PRIMARY_CATEGORIES
        if cat in category_entries
    }
    counts_by_category = {
        cat: len(category_entries[cat]["models"])
        for cat in ALL_CATEGORIES
        if cat in category_entries
    }

    payload: dict[str, Any] = {
        "schemaVersion": SCHEMA_VERSION,
        "syncStatus": sync_status,
        "generatedAt": generated_at or utc_now_iso(),
        "contentHash": "",
        "source": {
            "endpoint": endpoint,
            "totalFetchedModels": total_fetched_models,
            "repository": repository or None,
        },
        "summary": {
            "primaryCategories": list(PRIMARY_CATEGORIES),
            "recommendedModels": recommended_models,
            "countsByCategory": counts_by_category,
        },
        "categories": category_entries,
    }
    payload["contentHash"] = compute_content_hash(payload)
    return payload


def build_recommended_summary(catalog: dict[str, Any]) -> dict[str, Any]:
    """Build the lightweight recommended.json payload from a full catalog."""
    categories_summary: dict[str, Any] = {}
    for cat in PRIMARY_CATEGORIES:
        entry = catalog["categories"][cat]
        rec = entry["recommendation"]
        active_id = rec["activeModel"]
        active_details = next((m for m in entry["models"] if m["id"] == active_id), None)
        categories_summary[cat] = {
            "id": entry["id"],
            "label": entry["label"],
            "labelEn": entry["labelEn"],
            "description": entry["description"],
            "recommendation": rec,
            "activeModelDetails": active_details,
            "modelCount": len(entry["models"]),
        }

    return {
        "schemaVersion": catalog["schemaVersion"],
        "syncStatus": catalog["syncStatus"],
        "generatedAt": catalog["generatedAt"],
        "contentHash": catalog["contentHash"],
        "source": catalog["source"],
        "recommendedModels": catalog["summary"]["recommendedModels"],
        "categories": categories_summary,
    }


def build_category_payload(catalog: dict[str, Any], category_id: str) -> dict[str, Any]:
    """Build an individual categories/<id>.json payload."""
    entry = catalog["categories"][category_id]
    return {
        "schemaVersion": catalog["schemaVersion"],
        "syncStatus": catalog["syncStatus"],
        "generatedAt": catalog["generatedAt"],
        "contentHash": catalog["contentHash"],
        "source": catalog["source"],
        "category": entry,
    }


def build_placeholder_catalog(
    categories_cfg: dict[str, Any],
    recommendations_cfg: dict[str, Any],
    repository: str | None = None,
) -> dict[str, Any]:
    """Build a schema-valid uninitialized catalog before the first live Gemini API sync."""
    from .recommender import apply_recommendations

    empty_categorized = {cat: [] for cat in ALL_CATEGORIES}
    entries = apply_recommendations(empty_categorized, categories_cfg, recommendations_cfg)
    return build_catalog(
        category_entries=entries,
        total_fetched_models=0,
        endpoint=DEFAULT_ENDPOINT,
        repository=repository,
        sync_status="uninitialized",
    )


def read_existing_hash(models_json_path: Path) -> str | None:
    """Read contentHash from an existing models.json if available."""
    if not models_json_path.exists():
        return None
    try:
        data = json.loads(models_json_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("contentHash"), str):
            return data["contentHash"]
    except Exception:
        return None
    return None


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_catalog_outputs(
    catalog: dict[str, Any],
    output_dir: Path,
    pages_dir: Path | None = None,
    site_dir: Path | None = None,
    schema_file: Path | None = None,
    skip_data_write_if_unchanged: bool = False,
    force: bool = False,
) -> bool:
    """Write models.json, recommended.json, categories/*.json, and optional GitHub Pages bundle.

    Returns True if the catalog content changed compared to existing output_dir/models.json.
    """
    existing_hash = read_existing_hash(output_dir / "models.json")
    changed = force or (existing_hash != catalog["contentHash"])

    if changed or not skip_data_write_if_unchanged:
        _write_json(output_dir / "models.json", catalog)
        _write_json(output_dir / "recommended.json", build_recommended_summary(catalog))
        for cat in ALL_CATEGORIES:
            _write_json(output_dir / "categories" / f"{cat}.json", build_category_payload(catalog, cat))

    if pages_dir is not None:
        if pages_dir.exists():
            shutil.rmtree(pages_dir)
        pages_dir.mkdir(parents=True, exist_ok=True)

        if site_dir and site_dir.exists():
            for item in site_dir.iterdir():
                dest = pages_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)

        if schema_file and schema_file.exists():
            schema_dest = pages_dir / "schema" / schema_file.name
            schema_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(schema_file, schema_dest)

        # Publish JSON endpoints at root of GitHub Pages AND under /data/ for compatibility
        json_targets = [pages_dir, pages_dir / "data"]
        recommended_payload = build_recommended_summary(catalog)
        category_payloads = {cat: build_category_payload(catalog, cat) for cat in ALL_CATEGORIES}

        for target in json_targets:
            _write_json(target / "models.json", catalog)
            _write_json(target / "recommended.json", recommended_payload)
            for cat, cat_payload in category_payloads.items():
                _write_json(target / "categories" / f"{cat}.json", cat_payload)

    return changed

