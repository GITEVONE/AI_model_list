"""End-to-end tests for gemini_models.builder and CLI sync."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from gemini_models.cli import main

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "sample_api_models.json"


class BuilderTests(unittest.TestCase):
    def test_cli_sync_emits_catalog_and_pages_and_skips_when_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "data"
            pages_dir = tmp_path / "_site"

            rc1 = main(
                [
                    "sync",
                    "--input-file",
                    str(FIXTURE_PATH),
                    "--config-dir",
                    str(ROOT / "config"),
                    "--output-dir",
                    str(out_dir),
                    "--pages-dir",
                    str(pages_dir),
                    "--site-dir",
                    str(ROOT / "site"),
                    "--schema-file",
                    str(ROOT / "schema" / "models.schema.json"),
                    "--repository",
                    "example/gemini-models",
                    "--skip-if-unchanged",
                ]
            )
            self.assertEqual(rc1, 0)

            models_json = json.loads((out_dir / "models.json").read_text(encoding="utf-8"))
            recommended_json = json.loads((out_dir / "recommended.json").read_text(encoding="utf-8"))

            self.assertEqual(models_json["syncStatus"], "synced")
            self.assertEqual(models_json["source"]["repository"], "example/gemini-models")
            self.assertEqual(recommended_json["recommendedModels"]["document"], "gemini-4-carbon")
            self.assertEqual(recommended_json["recommendedModels"]["music"], "lyria-3.5")

            for cat in ("document", "image", "music", "tts", "video", "other"):
                self.assertTrue((out_dir / "categories" / f"{cat}.json").exists())
                self.assertTrue((pages_dir / "categories" / f"{cat}.json").exists())

            self.assertTrue((pages_dir / "index.html").exists())
            self.assertTrue((pages_dir / "models.json").exists())
            self.assertTrue((pages_dir / "recommended.json").exists())
            self.assertTrue((pages_dir / "schema" / "models.schema.json").exists())

            initial_mtime = (out_dir / "models.json").stat().st_mtime_ns
            # Second run with identical input should skip rewriting data/models.json
            rc2 = main(
                [
                    "sync",
                    "--input-file",
                    str(FIXTURE_PATH),
                    "--config-dir",
                    str(ROOT / "config"),
                    "--output-dir",
                    str(out_dir),
                    "--repository",
                    "example/gemini-models",
                    "--skip-if-unchanged",
                ]
            )
            self.assertEqual(rc2, 0)
            self.assertEqual((out_dir / "models.json").stat().st_mtime_ns, initial_mtime)


if __name__ == "__main__":
    unittest.main()

