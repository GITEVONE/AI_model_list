"""Programmatic and CLI helpers for updating config/recommendations.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import PRIMARY_CATEGORIES
from .classifier import normalize_model_id


class RecommendationConfigError(ValueError):
    """Raised when a recommendation update request is invalid."""


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def update_recommendation(
    config_path: Path,
    category: str,
    mode: str,
    model_id: str | None = None,
    note: str = "",
    verify_against: Path | None = None,
    strict: bool = False,
) -> tuple[dict[str, Any], str | None]:
    """Update a category's recommendation mode and target model in config/recommendations.json.

    Returns (updated_config, optional_warning).
    """
    cat = (category or "").strip()
    if cat not in PRIMARY_CATEGORIES:
        raise RecommendationConfigError(
            f"Unsupported category '{cat}'. Expected one of: {', '.join(PRIMARY_CATEGORIES)}."
        )

    normalized_mode = (mode or "").strip().lower()
    if normalized_mode not in {"auto", "manual"}:
        raise RecommendationConfigError("Mode must be either 'auto' or 'manual'.")

    cfg = load_json(config_path)
    categories_map = cfg.setdefault("categories", {})

    warning: str | None = None
    normalized_model: str | None = None

    if normalized_mode == "manual":
        if not model_id or not model_id.strip():
            raise RecommendationConfigError("model_id is required when mode is 'manual'.")
        normalized_model = normalize_model_id(model_id)

        if verify_against is not None and verify_against.exists():
            catalog = load_json(verify_against)
            cat_models = catalog.get("categories", {}).get(cat, {}).get("models", [])
            known_ids = {m.get("id") for m in cat_models if isinstance(m, dict)}
            if known_ids and normalized_model not in known_ids:
                msg = (
                    f"Model '{normalized_model}' was not found in current '{cat}' catalog "
                    f"({verify_against})."
                )
                if strict:
                    raise RecommendationConfigError(msg)
                warning = msg

        categories_map[cat] = {
            "mode": "manual",
            "recommendedModel": normalized_model,
            "note": (note or "").strip(),
        }
    else:
        categories_map[cat] = {
            "mode": "auto",
            "recommendedModel": None,
            "note": (note or "").strip(),
        }

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg, warning

