"""Tests for gemini_models.recommender."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from gemini_models.classifier import classify_all
from gemini_models.recommender import apply_recommendations, extract_date_and_revision, extract_version_tuple

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "sample_api_models.json"
CATEGORIES_CFG_PATH = ROOT / "config" / "categories.json"


class RecommenderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw_models = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["models"]
        self.categories_cfg = json.loads(CATEGORIES_CFG_PATH.read_text(encoding="utf-8"))

    def test_version_and_date_parsing(self) -> None:
        self.assertEqual(extract_version_tuple("gemini-4-carbon"), (4, 0, 0))
        self.assertEqual(extract_version_tuple("gemini-3.8-flash-tts"), (3, 8, 0))
        self.assertEqual(extract_version_tuple("gemini-2.5-pro-preview-05-06"), (2, 5, 0))
        self.assertEqual(extract_version_tuple("imagen-3.0-generate-002"), (3, 0, 0))
        self.assertEqual(extract_version_tuple("veo-3.1-generate-preview"), (3, 1, 0))
        self.assertEqual(extract_version_tuple("gemma-3-27b-it"), (3, 0, 0))
        self.assertEqual(extract_version_tuple("gemini-exp-1206"), (0, 0, 0))

        self.assertEqual(extract_date_and_revision("gemini-2.5-pro-preview-05-06"), (0, 5, 6, 0))
        self.assertEqual(extract_date_and_revision("imagen-3.0-generate-002"), (0, 0, 0, 2))

    def test_auto_recommendations_across_all_categories(self) -> None:
        rec_cfg = {
            "categories": {
                cat: {"mode": "auto", "recommendedModel": None, "note": ""}
                for cat in ("document", "image", "music", "tts", "video")
            }
        }
        categorized = classify_all(self.raw_models, overrides=rec_cfg)
        result = apply_recommendations(categorized, self.categories_cfg, rec_cfg)

        self.assertEqual(result["document"]["recommendation"]["activeModel"], "gemini-4-carbon")
        # Both imagen-3.0-generate-002 and gemini-3-pro-image-preview are v3.0; stable beats preview
        self.assertEqual(result["image"]["recommendation"]["activeModel"], "imagen-3.0-generate-002")
        self.assertEqual(result["music"]["recommendation"]["activeModel"], "lyria-3.5")
        self.assertEqual(result["tts"]["recommendation"]["activeModel"], "gemini-3.8-flash-tts")
        self.assertEqual(result["video"]["recommendation"]["activeModel"], "veo-3.1-generate-preview")

        for cat in ("document", "image", "music", "tts", "video"):
            rec_models = [m for m in result[cat]["models"] if m["isRecommended"]]
            self.assertEqual(len(rec_models), 1)
            self.assertEqual(rec_models[0]["recommendationSource"], "auto")

    def test_manual_override_and_newer_auto_notice(self) -> None:
        rec_cfg = {
            "categories": {
                "document": {
                    "mode": "manual",
                    "recommendedModel": "gemini-2.5-pro",
                    "note": "안정 검증된 2.5 Pro 사용",
                },
                "image": {"mode": "auto", "recommendedModel": None, "note": ""},
                "music": {"mode": "auto", "recommendedModel": None, "note": ""},
                "tts": {"mode": "auto", "recommendedModel": None, "note": ""},
                "video": {"mode": "auto", "recommendedModel": None, "note": ""},
            }
        }
        categorized = classify_all(self.raw_models, overrides=rec_cfg)
        result = apply_recommendations(categorized, self.categories_cfg, rec_cfg)

        doc_rec = result["document"]["recommendation"]
        self.assertEqual(doc_rec["mode"], "manual")
        self.assertEqual(doc_rec["activeModel"], "gemini-2.5-pro")
        self.assertEqual(doc_rec["autoRecommendedModel"], "gemini-4-carbon")
        self.assertTrue(doc_rec["newerAutoModelAvailable"])
        self.assertIsNone(doc_rec["warning"])

        pinned = next(m for m in result["document"]["models"] if m["id"] == "gemini-2.5-pro")
        self.assertTrue(pinned["isRecommended"])
        self.assertEqual(pinned["recommendationSource"], "manual")

    def test_missing_manual_model_falls_back_to_auto_with_warning(self) -> None:
        rec_cfg = {
            "categories": {
                "document": {
                    "mode": "manual",
                    "recommendedModel": "gemini-nonexistent-99",
                    "note": "테스트",
                },
                "image": {"mode": "auto", "recommendedModel": None, "note": ""},
                "music": {"mode": "auto", "recommendedModel": None, "note": ""},
                "tts": {"mode": "auto", "recommendedModel": None, "note": ""},
                "video": {"mode": "auto", "recommendedModel": None, "note": ""},
            }
        }
        categorized = classify_all(self.raw_models, overrides=rec_cfg)
        result = apply_recommendations(categorized, self.categories_cfg, rec_cfg)

        doc_rec = result["document"]["recommendation"]
        self.assertEqual(doc_rec["mode"], "auto_fallback")
        self.assertEqual(doc_rec["activeModel"], "gemini-4-carbon")
        self.assertIsNotNone(doc_rec["warning"])


if __name__ == "__main__":
    unittest.main()
