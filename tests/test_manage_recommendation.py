"""Tests for gemini_models.manage_recommendation and recommend CLI."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from gemini_models.cli import main

ROOT = Path(__file__).resolve().parent.parent


class ManageRecommendationTests(unittest.TestCase):
    def test_set_manual_and_reset_to_auto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "recommendations.json"
            cfg_path.write_text(
                (ROOT / "config" / "recommendations.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )

            rc_manual = main(
                [
                    "recommend",
                    "--category",
                    "document",
                    "--mode",
                    "manual",
                    "--model-id",
                    "models/gemini-2.5-pro",
                    "--note",
                    "Pin stable model",
                    "--config-file",
                    str(cfg_path),
                ]
            )
            self.assertEqual(rc_manual, 0)
            updated = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["categories"]["document"]["mode"], "manual")
            self.assertEqual(updated["categories"]["document"]["recommendedModel"], "gemini-2.5-pro")
            self.assertEqual(updated["categories"]["document"]["note"], "Pin stable model")

            rc_auto = main(
                [
                    "recommend",
                    "--category",
                    "document",
                    "--mode",
                    "auto",
                    "--config-file",
                    str(cfg_path),
                ]
            )
            self.assertEqual(rc_auto, 0)
            reverted = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(reverted["categories"]["document"]["mode"], "auto")
            self.assertIsNone(reverted["categories"]["document"]["recommendedModel"])

    def test_manual_without_model_id_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "recommendations.json"
            cfg_path.write_text(
                (ROOT / "config" / "recommendations.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            rc = main(
                [
                    "recommend",
                    "--category",
                    "image",
                    "--mode",
                    "manual",
                    "--config-file",
                    str(cfg_path),
                ]
            )
            self.assertNotEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()

