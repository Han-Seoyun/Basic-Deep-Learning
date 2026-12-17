"""Synthetic, network-free tests for bounded derived-evidence recovery."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "recover_derived", Path(__file__).with_name("recover_derived.py"))
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RecoveryTests(unittest.TestCase):
    def make_project(self, folder: str, generated=b"expected\n", raw=b"raw\n"):
        root = Path(folder).resolve()
        (root / "skill/scripts").mkdir(parents=True)
        (root / "experiment/selection_trace").mkdir(parents=True)
        script = root / "skill/scripts/selection_trace.py"
        script.write_text(
            "from pathlib import Path\n"
            "p=Path(__file__).resolve().parents[2]/'experiment/selection_trace'\n"
            "p.mkdir(parents=True,exist_ok=True)\n"
            f"(p/'summary.json').write_bytes({generated!r})\n", encoding="utf-8")
        source = root / "experiment/raw.txt"
        source.write_bytes(raw)
        entries = [
            {"path": "skill/scripts/selection_trace.py", "sha256": app.sha256(script)},
            {"path": "experiment/raw.txt", "sha256": digest(raw)},
            {"path": "experiment/selection_trace/summary.json", "sha256": digest(generated)},
        ]
        manifest = root / app.MANIFEST
        manifest.write_text(json.dumps({"schema_version": 1, "files": entries}), encoding="utf-8")
        recipes = (("selection_trace", "skill/scripts/selection_trace.py",
                    ("experiment/selection_trace/summary.json",)),)
        return root, manifest.read_bytes(), recipes

    def call(self, root, recipes):
        recoverable = frozenset(p for _, _, paths in recipes for p in paths)
        with patch.object(app, "RECIPES", recipes), patch.object(app, "RECOVERABLE", recoverable), \
                patch.dict(os.environ, {"DHODH_ISOLATED_SUBMISSION": str(root)}), \
                patch("pathlib.Path.cwd", return_value=root):
            return app.recover(root)

    def test_missing_derived_asset_is_recovered_and_manifest_stays_fixed(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder)
            result = self.call(root, recipes)
            self.assertEqual(result["status"], "recovered")
            self.assertEqual((root / "experiment/selection_trace/summary.json").read_bytes(), b"expected\n")
            self.assertEqual((root / app.MANIFEST).read_bytes(), manifest)
            report = json.loads((root / "report/recovery.json").read_bytes())
            self.assertEqual(report["repaired"], ["experiment/selection_trace/summary.json"])

    def test_hash_mismatched_derived_asset_is_recovered(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder)
            derived = root / "experiment/selection_trace/summary.json"
            derived.write_bytes(b"damaged\n")
            result = self.call(root, recipes)
            self.assertEqual(result["before"]["experiment/selection_trace/summary.json"]["reason"],
                             "hash_mismatch")
            self.assertEqual(derived.read_bytes(), b"expected\n")
            self.assertEqual((root / app.MANIFEST).read_bytes(), manifest)

    def test_clean_copy_does_not_create_feedback_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder)
            (root / "experiment/selection_trace/summary.json").write_bytes(b"expected\n")
            result = self.call(root, recipes)
            self.assertEqual(result["status"], "clean")
            self.assertFalse((root / "report/recovery.json").exists())
            self.assertEqual((root / app.MANIFEST).read_bytes(), manifest)

    def test_changed_raw_input_blocks_before_generator_or_write(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder)
            (root / "experiment/raw.txt").write_bytes(b"changed")
            with self.assertRaisesRegex(SystemExit, "non-derived"):
                self.call(root, recipes)
            self.assertFalse((root / "experiment/selection_trace/summary.json").exists())
            self.assertFalse((root / "report/recovery.json").exists())
            self.assertEqual((root / app.MANIFEST).read_bytes(), manifest)

    def test_generator_must_be_pinned_before_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder)
            data = json.loads(manifest)
            data["files"] = [item for item in data["files"]
                             if item["path"] != "skill/scripts/selection_trace.py"]
            (root / app.MANIFEST).write_text(json.dumps(data), encoding="utf-8")
            current_manifest = (root / app.MANIFEST).read_bytes()
            with self.assertRaisesRegex(SystemExit, "generators are not pinned"):
                self.call(root, recipes)
            self.assertFalse((root / "experiment/selection_trace/summary.json").exists())
            self.assertFalse((root / "report/recovery.json").exists())
            self.assertEqual((root / app.MANIFEST).read_bytes(), current_manifest)

    def test_nonportable_regeneration_is_never_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            root, manifest, recipes = self.make_project(folder, generated=b"expected\n")
            # Keep the pinned expected digest, then make the generator non-portable.
            script = root / "skill/scripts/selection_trace.py"
            script.write_text(script.read_text(encoding="utf-8").replace("expected", "different"),
                              encoding="utf-8")
            data = json.loads((root / app.MANIFEST).read_bytes())
            data["files"][0]["sha256"] = app.sha256(script)
            (root / app.MANIFEST).write_text(json.dumps(data), encoding="utf-8")
            current_manifest = (root / app.MANIFEST).read_bytes()
            with self.assertRaisesRegex(RuntimeError, "pinned manifest"):
                self.call(root, recipes)
            self.assertFalse((root / "experiment/selection_trace/summary.json").exists())
            self.assertFalse((root / "report/recovery.json").exists())
            self.assertEqual((root / app.MANIFEST).read_bytes(), current_manifest)

    def test_guard_requires_declared_absolute_working_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with patch.dict(os.environ, {"DHODH_ISOLATED_SUBMISSION": "relative"}):
                with self.assertRaisesRegex(SystemExit, "absolute"):
                    app.require_isolated(root)


if __name__ == "__main__":
    unittest.main()
