"""Version ranking, auto-recommendation, and manual override resolution."""

from __future__ import annotations

import re
from typing import Any

from . import ALL_CATEGORIES, PRIMARY_CATEGORIES
from .classifier import normalize_model_id

_DATE_YMD_RE = re.compile(r"(?:^|[-_])(20\d{2})[-_](0?[1-9]|1[0-2])(?:[-_](0?[1-9]|[12]\d|3[01]))?(?=$|[-_])")
_DATE_MY_RE = re.compile(r"(?:^|[-_])(0?[1-9]|1[0-2])[-_](20\d{2})(?=$|[-_])")
_DATE_MD_RE = re.compile(r"(?:^|[-_])(0[1-9]|1[0-2])[-_](0[1-9]|[12]\d|3[01])(?=$|[-_])")
_DATE_COMPACT_RE = re.compile(r"(?:^|[-_])((?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))(?=$|[-_])")
_REV_RE = re.compile(r"(?:^|[-_])(0\d{2})(?=$|[-_])")
_DEPRECATED_RE = re.compile(r"\b(deprecated|discontinued|shut\s*down|legacy)\b", re.IGNORECASE)
_SNAPSHOT_SUFFIX_RE = re.compile(
    r"(?:-|_)(\d{4}-\d{2}(?:-\d{2})?|\d{2}-\d{4}|\d{2}-\d{2}|0\d{2}|\d{4}|latest)$",
    re.IGNORECASE,
)

_STABILITY_SCORE = {
    "stable": 3,
    "preview": 2,
    "experimental": 1,
}

_DEFAULT_TIER_SCORES = {
    "document": {
        "carbon": 6,
        "ultra": 6,
        "neon": 5,
        "pro": 5,
        "hydrogen": 4,
        "flash": 3,
        "lite": 1,
        "flash-lite": 1,
        "mini": 1,
        "nano": 1,
    },
    "default": {
        "ultra": 6,
        "pro": 5,
        "omni": 4,
        "flash": 3,
        "fast": 2,
        "lite": 1,
        "mini": 1,
    },
}


def _strip_date_and_revision_tokens(model_id: str) -> str:
    cleaned = _DATE_YMD_RE.sub("", model_id)
    cleaned = _DATE_MY_RE.sub("", cleaned)
    cleaned = _DATE_MD_RE.sub("", cleaned)
    cleaned = _DATE_COMPACT_RE.sub("", cleaned)
    cleaned = _REV_RE.sub("", cleaned)
    return cleaned


def _parse_version_str(text: str) -> tuple[int, int, int] | None:
    match = re.fullmatch(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", text.strip())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def extract_version_tuple(model_id: str, version_field: str | None = None) -> tuple[int, int, int]:
    """Extract a semantic version tuple from the model ID, falling back to version_field."""
    stripped = _strip_date_and_revision_tokens(model_id.lower())

    # Prefer dotted versions like 3.8, 2.5, 3.1, 1.2
    dotted_match = re.search(r"(?:^|[-_])(\d+\.\d+(?:\.\d+)?)(?=$|[-_])", stripped)
    if dotted_match:
        parsed = _parse_version_str(dotted_match.group(1))
        if parsed:
            return parsed

    # Otherwise match standalone 1-2 digit major versions like gemini-4-carbon or gemma-3-27b
    # Avoid parameter sizes such as 27b or zero-padded revision/date numbers.
    int_match = re.search(r"(?:^|[-_])([1-9]\d?)(?=$|[-_])", stripped)
    if int_match:
        return (int(int_match.group(1)), 0, 0)

    if version_field:
        vf = str(version_field).strip()
        if not re.fullmatch(r"0\d+", vf):
            parsed = _parse_version_str(vf)
            if parsed and parsed[0] < 100:
                return parsed

    return (0, 0, 0)


def extract_date_and_revision(model_id: str) -> tuple[int, int, int, int]:
    """Extract (year, month, day, revision) from dated or revisioned model IDs."""
    lowered = model_id.lower()
    year = 0
    month = 0
    day = 0
    rev = 0

    ymd = _DATE_YMD_RE.search(lowered)
    if ymd:
        year = int(ymd.group(1))
        month = int(ymd.group(2))
        day = int(ymd.group(3) or 0)
    else:
        my = _DATE_MY_RE.search(lowered)
        if my:
            month = int(my.group(1))
            year = int(my.group(2))
        else:
            md = _DATE_MD_RE.search(lowered)
            if md:
                month = int(md.group(1))
                day = int(md.group(2))
            else:
                compact = _DATE_COMPACT_RE.search(lowered)
                if compact:
                    val = compact.group(1)
                    month = int(val[:2])
                    day = int(val[2:])

    rev_match = _REV_RE.search(lowered)
    if rev_match:
        rev = int(rev_match.group(1))

    return (year, month, day, rev)


def _compute_tier_score(model_id: str, category: str, tier_order: list[str] | None = None) -> int:
    lowered = model_id.lower()
    if tier_order:
        # Highest priority tier is index 0
        total = len(tier_order)
        for idx, token in enumerate(tier_order):
            if re.search(rf"(?:^|[-_]){re.escape(token.lower())}(?:$|[-_])", lowered):
                return (total - idx) + 1
        return 2

    scores = _DEFAULT_TIER_SCORES["document" if category == "document" else "default"]
    # Check compound tokens first (e.g., flash-lite before flash)
    for token in sorted(scores.keys(), key=len, reverse=True):
        if re.search(rf"(?:^|[-_]){re.escape(token)}(?:$|[-_])", lowered):
            return scores[token]
    return 2


def compute_auto_rank_key(
    model: dict[str, Any],
    category: str,
    category_policy: dict[str, Any] | None = None,
) -> tuple[Any, ...]:
    """Compute a sortable ranking key where larger values indicate higher recommendation priority."""
    policy = category_policy or {}
    model_id = str(model["id"])
    lowered = model_id.lower()
    text_blob = f"{model.get('displayName', '')} {model.get('description', '')}"

    not_deprecated = 0 if _DEPRECATED_RE.search(text_blob) else 1
    stability = str(model.get("stability") or "stable")
    not_experimental = 0 if stability == "experimental" else 1

    version_tuple = extract_version_tuple(model_id, model.get("version"))
    is_latest_alias = lowered.endswith("-latest") or lowered == "latest"
    has_explicit_version = 1 if (version_tuple > (0, 0, 0) and not is_latest_alias) else 0

    stability_score = _STABILITY_SCORE.get(stability, 1)
    tier_order = policy.get("tierOrder") if isinstance(policy.get("tierOrder"), list) else None
    tier_score = _compute_tier_score(model_id, category, tier_order=tier_order)

    is_canonical = 0 if _SNAPSHOT_SUFFIX_RE.search(lowered) else 1
    date_rev = extract_date_and_revision(model_id)

    return (
        not_deprecated,
        not_experimental,
        has_explicit_version,
        version_tuple,
        stability_score,
        tier_score,
        is_canonical,
        date_rev,
        model_id,
    )


def apply_recommendations(
    categorized: dict[str, list[dict[str, Any]]],
    categories_cfg: dict[str, Any],
    recommendations_cfg: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Rank models within each category and apply auto or manual recommendations."""
    cat_meta_map = categories_cfg.get("categories", {})
    rec_overrides = recommendations_cfg.get("categories", {})
    results: dict[str, dict[str, Any]] = {}

    for category in ALL_CATEGORIES:
        cat_meta = cat_meta_map.get(category, {})
        policy = cat_meta.get("autoRecommendPolicy", {})
        models = [dict(m) for m in categorized.get(category, [])]

        ranked = sorted(
            models,
            key=lambda m: compute_auto_rank_key(m, category=category, category_policy=policy),
            reverse=True,
        )

        for idx, item in enumerate(ranked, start=1):
            item["autoRank"] = idx
            item["isRecommended"] = False
            item["recommendationSource"] = None

        auto_best = ranked[0]["id"] if ranked else None
        manual_cfg = rec_overrides.get(category, {}) if category in PRIMARY_CATEGORIES else {}
        configured_mode = str(manual_cfg.get("mode") or "auto").strip().lower()
        configured_model_raw = manual_cfg.get("recommendedModel")
        configured_model = normalize_model_id(str(configured_model_raw)) if configured_model_raw else None
        note = str(manual_cfg.get("note") or "")

        active_model: str | None = None
        effective_mode = "auto"
        newer_auto_available = False
        warning: str | None = None

        if configured_mode == "manual" and configured_model:
            matched = next((m for m in ranked if m["id"] == configured_model), None)
            if matched is not None:
                matched["isRecommended"] = True
                matched["recommendationSource"] = "manual"
                active_model = matched["id"]
                effective_mode = "manual"
                newer_auto_available = bool(auto_best and auto_best != active_model)
            else:
                if ranked:
                    ranked[0]["isRecommended"] = True
                    ranked[0]["recommendationSource"] = "auto"
                active_model = auto_best
                effective_mode = "auto_fallback"
                warning = (
                    f"수동 지정 모델 '{configured_model}'을(를) 현재 Gemini API 목록에서 찾을 수 없어 "
                    f"자동 추천 모델({auto_best})로 대체되었습니다."
                    if auto_best
                    else f"수동 지정 모델 '{configured_model}'을(를) 찾을 수 없고 대체할 모델도 없습니다."
                )
        else:
            if ranked:
                ranked[0]["isRecommended"] = True
                ranked[0]["recommendationSource"] = "auto"
            active_model = auto_best
            effective_mode = "auto"

        results[category] = {
            "id": category,
            "label": cat_meta.get("label", category),
            "labelEn": cat_meta.get("labelEn", category),
            "description": cat_meta.get("description", ""),
            "recommendation": {
                "mode": effective_mode,
                "activeModel": active_model,
                "autoRecommendedModel": auto_best,
                "manualConfiguredModel": configured_model,
                "newerAutoModelAvailable": newer_auto_available,
                "note": note,
                "warning": warning,
            },
            "models": ranked,
        }

    return results

