"""Model normalization and purpose-based classification."""

from __future__ import annotations

import re
from typing import Any

from . import ALL_CATEGORIES, PRIMARY_CATEGORIES

_EXPERIMENTAL_RE = re.compile(r"(^|[-_\s])(exp|experimental|alpha)($|[-_\s\d])", re.IGNORECASE)
_PREVIEW_RE = re.compile(r"(^|[-_\s])(preview|beta)($|[-_\s\d])", re.IGNORECASE)

_MUSIC_RE = re.compile(r"(^|[-_])(lyria|music)($|[-_])", re.IGNORECASE)
_TTS_RE = re.compile(r"(^|[-_])tts($|[-_])", re.IGNORECASE)
_VIDEO_RE = re.compile(r"(^|[-_])(veo|genie|video|omni)($|[-_])", re.IGNORECASE)
_IMAGE_RE = re.compile(r"(^|[-_])(imagen|image|nano-banana)($|[-_])", re.IGNORECASE)
_OTHER_UTILITY_RE = re.compile(
    r"(^|[-_])(embedding|aqa|decision|robotics|computer-use|live|native-audio|gemma|bison|gecko|learnlm)($|[-_])",
    re.IGNORECASE,
)


def normalize_model_id(name_or_id: str) -> str:
    """Strip a leading 'models/' resource prefix from a Gemini model identifier."""
    value = (name_or_id or "").strip()
    if value.startswith("models/"):
        return value[len("models/") :]
    return value


def detect_stability(model_id: str, display_name: str = "") -> str:
    """Classify a model's stability tier as experimental, preview, or stable."""
    combined = f"{model_id} {display_name}".strip()
    if _EXPERIMENTAL_RE.search(combined):
        return "experimental"
    if _PREVIEW_RE.search(combined):
        return "preview"
    return "stable"


def normalize_model_record(raw: dict[str, Any], origin: str = "api") -> dict[str, Any]:
    """Convert a raw Gemini API model payload into a normalized catalog record."""
    raw_name = str(raw.get("name") or "").strip()
    raw_id = str(raw.get("id") or "").strip()
    model_id = normalize_model_id(raw_id or raw_name or str(raw.get("baseModelId") or ""))
    full_name = raw_name if raw_name.startswith("models/") else f"models/{model_id}"
    display_name = str(raw.get("displayName") or model_id).strip()
    description = str(raw.get("description") or "").strip()
    base_model_id = raw.get("baseModelId")
    if base_model_id is not None:
        base_model_id = normalize_model_id(str(base_model_id))

    raw_methods = raw.get("supportedGenerationMethods") or raw.get("supportedActions") or []
    methods = [str(m) for m in raw_methods if isinstance(m, str)]

    stability = str(raw.get("stability") or "").strip().lower()
    if stability not in {"stable", "preview", "experimental"}:
        stability = detect_stability(model_id, display_name)

    return {
        "id": model_id,
        "name": full_name,
        "baseModelId": base_model_id or None,
        "displayName": display_name,
        "description": description,
        "version": str(raw["version"]).strip() if raw.get("version") is not None else None,
        "inputTokenLimit": int(raw["inputTokenLimit"]) if raw.get("inputTokenLimit") is not None else None,
        "outputTokenLimit": int(raw["outputTokenLimit"]) if raw.get("outputTokenLimit") is not None else None,
        "supportedGenerationMethods": methods,
        "temperature": float(raw["temperature"]) if raw.get("temperature") is not None else None,
        "topP": float(raw["topP"]) if raw.get("topP") is not None else None,
        "topK": int(raw["topK"]) if raw.get("topK") is not None else None,
        "thinking": bool(raw["thinking"]) if raw.get("thinking") is not None else None,
        "stability": stability,
        "origin": origin,
    }


def _resolve_override_categories(raw_override: Any) -> list[str]:
    if isinstance(raw_override, str):
        items = [raw_override]
    elif isinstance(raw_override, list):
        items = [str(x) for x in raw_override]
    else:
        return []
    valid = [cat for cat in items if cat in ALL_CATEGORIES]
    return valid


def classify_model(record: dict[str, Any], overrides: dict[str, Any] | None = None) -> list[str]:
    """Assign one or more purpose categories to a normalized model record.

    Returns an empty list if the model is explicitly excluded.
    """
    overrides = overrides or {}
    model_id = record["id"]
    model_name = record["name"]

    exclude_set = {normalize_model_id(str(x)) for x in overrides.get("excludeModels", [])}
    if model_id in exclude_set or normalize_model_id(model_name) in exclude_set:
        return []

    category_overrides = overrides.get("categoryOverrides", {})
    for key in (model_id, model_name):
        if key in category_overrides:
            resolved = _resolve_override_categories(category_overrides[key])
            if resolved:
                return resolved

    display_name = record.get("displayName", "")
    description = record.get("description", "")
    methods = set(record.get("supportedGenerationMethods") or [])
    id_lower = model_id.lower()
    display_lower = display_name.lower()
    desc_lower = description.lower()

    # 1. Music generation (checked before document/general)
    if _MUSIC_RE.search(id_lower) or "lyria" in id_lower or "music generation" in desc_lower:
        return ["music"]

    # 2. Text-to-Speech (TTS)
    if _TTS_RE.search(id_lower) or "tts" in display_lower or "text-to-speech" in desc_lower:
        return ["tts"]

    # 3. Video generation
    if (
        _VIDEO_RE.search(id_lower)
        or "gemini-omni" in id_lower
        or "video generation" in desc_lower
        or "text-to-video" in desc_lower
    ):
        return ["video"]

    # 4. Image generation
    if (
        _IMAGE_RE.search(id_lower)
        or "image-generation" in id_lower
        or "image generation" in desc_lower
        or "text-to-image" in desc_lower
    ):
        return ["image"]

    # 5. Specialized non-document utilities (embeddings, live audio, decision, open weights, legacy)
    if _OTHER_UTILITY_RE.search(id_lower):
        return ["other"]
    if not methods.intersection({"generateContent", "predict"}):
        return ["other"]

    # 6. Document / text / general multimodal generation
    if id_lower.startswith("gemini-") and "generateContent" in methods:
        return ["document"]

    return ["other"]


def classify_all(
    raw_models: list[dict[str, Any]],
    overrides: dict[str, Any] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Normalize, merge manual extraModels, and group models into all categories."""
    overrides = overrides or {}
    categorized: dict[str, list[dict[str, Any]]] = {cat: [] for cat in ALL_CATEGORIES}
    seen_ids: set[str] = set()

    merged_inputs: list[tuple[dict[str, Any], str]] = [(m, "api") for m in raw_models]
    for extra in overrides.get("extraModels", []):
        if isinstance(extra, dict):
            merged_inputs.append((extra, "manual"))

    for raw, origin in merged_inputs:
        record = normalize_model_record(raw, origin=origin)
        model_id = record["id"]
        if not model_id or model_id in seen_ids:
            continue
        seen_ids.add(model_id)

        # Allow explicit category field inside extraModels as convenience
        explicit_cats = None
        if origin == "manual" and "categories" in raw:
            explicit_cats = _resolve_override_categories(raw.get("categories"))
        elif origin == "manual" and "category" in raw:
            explicit_cats = _resolve_override_categories(raw.get("category"))

        categories = explicit_cats if explicit_cats else classify_model(record, overrides=overrides)
        for cat in categories:
            if cat in categorized:
                categorized[cat].append(dict(record))

    return categorized


def is_primary_category(category: str) -> bool:
    """Return True if the category is one of the 5 user-facing creative/document categories."""
    return category in PRIMARY_CATEGORIES

