"""Tests for gemini_models.classifier."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from gemini_models.classifier import classify_all

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "sample_api_models.json"


class ClassifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_models = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["models"]

    def test_classifies_all_five_categories_and_other(self) -> None:
        categorized = classify_all(self.raw_models, overrides={})
        ids_by_cat = {cat: {m["id"] for m in items} for cat, items in categorized.items()}

        self.assertIn("gemini-4-carbon", ids_by_cat["document"])
        self.assertIn("gemini-2.5-pro", ids_by_cat["document"])
        self.assertIn("gemini-3-pro-image-preview", ids_by_cat["image"])
        self.assertIn("imagen-3.0-generate-002", ids_by_cat["image"])
        self.assertIn("lyria-3.5", ids_by_cat["music"])
        self.assertIn("lyria-realtime-exp", ids_by_cat["music"])
        self.assertIn("gemini-3.8-flash-tts", ids_by_cat["tts"])
        self.assertIn("gemini-2.5-pro-preview-tts", ids_by_cat["tts"])
        self.assertIn("veo-3.1-generate-preview", ids_by_cat["video"])
        self.assertIn("gemini-omni-1.2-flash", ids_by_cat["video"])
        self.assertIn("gemini-embedding-2", ids_by_cat["other"])
        self.assertIn("gemini-4-live", ids_by_cat["other"])
        self.assertIn("gemini-decision-1", ids_by_cat["other"])
        self.assertIn("gemma-3-27b-it", ids_by_cat["other"])

        # Media models should not leak into document unless explicitly overridden
        self.assertNotIn("gemini-3.8-flash-tts", ids_by_cat["document"])
        self.assertNotIn("gemini-3-pro-image-preview", ids_by_cat["document"])
        self.assertNotIn("lyria-3.5", ids_by_cat["document"])

    def test_category_overrides_exclude_and_extra_models(self) -> None:
        overrides = {
            "excludeModels": ["gemini-2.0-flash-exp"],
            "categoryOverrides": {
                "gemini-4-live": ["tts", "other"],
            },
            "extraModels": [
                {
                    "id": "custom-music-studio-1",
                    "displayName": "Custom Music Studio 1",
                    "description": "Manual music model entry",
                    "categories": ["music"],
                    "supportedGenerationMethods": ["predict"],
                }
            ],
        }
        categorized = classify_all(self.raw_models, overrides=overrides)
        ids_by_cat = {cat: {m["id"] for m in items} for cat, items in categorized.items()}

        self.assertNotIn("gemini-2.0-flash-exp", ids_by_cat["document"])
        self.assertIn("gemini-4-live", ids_by_cat["tts"])
        self.assertIn("gemini-4-live", ids_by_cat["other"])
        self.assertIn("custom-music-studio-1", ids_by_cat["music"])

        custom_entry = next(m for m in categorized["music"] if m["id"] == "custom-music-studio-1")
        self.assertEqual(custom_entry["origin"], "manual")


if __name__ == "__main__":
    unittest.main()

