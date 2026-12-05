"""CLI entrypoint for syncing Gemini models, managing recommendations, and validating configs."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from . import PRIMARY_CATEGORIES
from .builder import build_catalog, build_placeholder_catalog, write_catalog_outputs
from .classifier import classify_all
from .fetcher import DEFAULT_ENDPOINT, fetch_models, load_models_from_file
from .manage_recommendation import RecommendationConfigError, update_recommendation
from .recommender import apply_recommendations


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_github_output(key: str, value: str) -> None:
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with Path(gh_output).open("a", encoding="utf-8") as fh:
            fh.write(f"{key}={value}\n")


def _cmd_sync(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir)
    output_dir = Path(args.output_dir)
    pages_dir = Path(args.pages_dir) if args.pages_dir else None
    site_dir = Path(args.site_dir) if args.site_dir else None
    schema_file = Path(args.schema_file) if args.schema_file else None

    categories_cfg = _load_json(config_dir / "categories.json")
    recommendations_cfg = _load_json(config_dir / "recommendations.json")

    if args.input_file:
        raw_models = load_models_from_file(Path(args.input_file))
    else:
        api_key = args.api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            print(
                "Error: GEMINI_API_KEY is not set. Provide --api-key, set GEMINI_API_KEY, or use --input-file.",
                file=sys.stderr,
            )
            return 2
        raw_models = fetch_models(api_key=api_key, endpoint=args.endpoint)

    categorized = classify_all(raw_models, overrides=recommendations_cfg)
    entries = apply_recommendations(categorized, categories_cfg, recommendations_cfg)

    repository = args.repository or os.environ.get("GITHUB_REPOSITORY") or None
    catalog = build_catalog(
        category_entries=entries,
        total_fetched_models=len(raw_models),
        endpoint=args.endpoint,
        repository=repository,
        sync_status="synced",
    )

    changed = write_catalog_outputs(
        catalog=catalog,
        output_dir=output_dir,
        pages_dir=pages_dir,
        site_dir=site_dir,
        schema_file=schema_file,
        skip_data_write_if_unchanged=args.skip_if_unchanged,
        force=args.force,
    )

    _write_github_output("changed", "true" if changed else "false")
    print(f"CHANGED={'true' if changed else 'false'}")
    print(f"Synced {len(raw_models)} models. Recommended: {json.dumps(catalog['summary']['recommendedModels'], ensure_ascii=False)}")
    return 0


def _cmd_recommend(args: argparse.Namespace) -> int:
    try:
        cfg, warning = update_recommendation(
            config_path=Path(args.config_file),
            category=args.category,
            mode=args.mode,
            model_id=args.model_id,
            note=args.note or "",
            verify_against=Path(args.verify_against) if args.verify_against else None,
            strict=args.strict,
        )
    except RecommendationConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if warning:
        print(f"Warning: {warning}", file=sys.stderr)
    print(json.dumps(cfg["categories"][args.category], ensure_ascii=False, indent=2))
    return 0


def _cmd_init_placeholder(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir)
    output_dir = Path(args.output_dir)
    pages_dir = Path(args.pages_dir) if args.pages_dir else None
    site_dir = Path(args.site_dir) if args.site_dir else None
    schema_file = Path(args.schema_file) if args.schema_file else None

    categories_cfg = _load_json(config_dir / "categories.json")
    recommendations_cfg = _load_json(config_dir / "recommendations.json")
    repository = args.repository or os.environ.get("GITHUB_REPOSITORY") or None

    catalog = build_placeholder_catalog(
        categories_cfg=categories_cfg,
        recommendations_cfg=recommendations_cfg,
        repository=repository,
    )
    write_catalog_outputs(
        catalog=catalog,
        output_dir=output_dir,
        pages_dir=pages_dir,
        site_dir=site_dir,
        schema_file=schema_file,
        force=True,
    )
    print(f"Initialized placeholder catalog in {output_dir}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    config_dir = Path(args.config_dir)
    data_dir = Path(args.data_dir)

    categories_cfg = _load_json(config_dir / "categories.json")
    recommendations_cfg = _load_json(config_dir / "recommendations.json")

    for cat in PRIMARY_CATEGORIES:
        if cat not in categories_cfg.get("categories", {}):
            print(f"Error: missing category '{cat}' in categories.json", file=sys.stderr)
            return 1
        rec = recommendations_cfg.get("categories", {}).get(cat)
        if not isinstance(rec, dict) or rec.get("mode") not in {"auto", "manual"}:
            print(f"Error: invalid recommendation entry for '{cat}' in recommendations.json", file=sys.stderr)
            return 1
        if rec.get("mode") == "manual" and not rec.get("recommendedModel"):
            print(f"Error: category '{cat}' is mode=manual without recommendedModel", file=sys.stderr)
            return 1

    models_file = data_dir / "models.json"
    if models_file.exists():
        catalog = _load_json(models_file)
        for required_key in ("schemaVersion", "syncStatus", "generatedAt", "contentHash", "source", "summary", "categories"):
            if required_key not in catalog:
                print(f"Error: missing '{required_key}' in {models_file}", file=sys.stderr)
                return 1
        for cat in PRIMARY_CATEGORIES:
            if cat not in catalog["categories"]:
                print(f"Error: missing category '{cat}' in {models_file}", file=sys.stderr)
                return 1

    print("Validation passed.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gemini_models", description="Gemini API model catalog manager")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Fetch Gemini models, classify, rank, and emit JSON files")
    p_sync.add_argument("--api-key", default=None, help="Gemini API key (defaults to GEMINI_API_KEY env var)")
    p_sync.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="Gemini models list API endpoint")
    p_sync.add_argument("--input-file", default=None, help="Read raw models JSON from local file instead of live API")
    p_sync.add_argument("--config-dir", default="config", help="Directory containing categories.json and recommendations.json")
    p_sync.add_argument("--output-dir", default="data", help="Output directory for generated JSON files")
    p_sync.add_argument("--pages-dir", default=None, help="Optional GitHub Pages output directory (e.g. _site)")
    p_sync.add_argument("--site-dir", default="site", help="Static dashboard directory to copy into --pages-dir")
    p_sync.add_argument("--schema-file", default="schema/models.schema.json", help="Schema file to copy into --pages-dir")
    p_sync.add_argument("--repository", default=None, help="GitHub owner/repo slug")
    p_sync.add_argument("--force", action="store_true", help="Force rewriting outputs even if contentHash is unchanged")
    p_sync.add_argument("--skip-if-unchanged", action="store_true", help="Skip rewriting output-dir when contentHash matches")
    p_sync.set_defaults(func=_cmd_sync)

    p_rec = sub.add_parser("recommend", help="Set auto or manual recommendation for a category")
    p_rec.add_argument("--category", required=True, choices=list(PRIMARY_CATEGORIES))
    p_rec.add_argument("--mode", required=True, choices=["auto", "manual"])
    p_rec.add_argument("--model-id", default=None, help="Model ID when mode=manual")
    p_rec.add_argument("--note", default="", help="Optional note explaining why this model is recommended")
    p_rec.add_argument("--config-file", default="config/recommendations.json", help="Path to recommendations.json")
    p_rec.add_argument("--verify-against", default=None, help="Optional models.json to check whether model-id exists")
    p_rec.add_argument("--strict", action="store_true", help="Fail if --model-id is not found in --verify-against")
    p_rec.set_defaults(func=_cmd_recommend)

    p_init = sub.add_parser("init-placeholder", help="Write initial uninitialized placeholder JSON files")
    p_init.add_argument("--config-dir", default="config")
    p_init.add_argument("--output-dir", default="data")
    p_init.add_argument("--pages-dir", default=None)
    p_init.add_argument("--site-dir", default="site")
    p_init.add_argument("--schema-file", default="schema/models.schema.json")
    p_init.add_argument("--repository", default=None)
    p_init.set_defaults(func=_cmd_init_placeholder)

    p_val = sub.add_parser("validate", help="Validate config files and generated models.json")
    p_val.add_argument("--config-dir", default="config")
    p_val.add_argument("--data-dir", default="data")
    p_val.set_defaults(func=_cmd_validate)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))

