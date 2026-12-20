"""Only synthetic file trees are pinned by this test suite."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import skill_integrity as integrity


class DependencyLayoutTests(unittest.TestCase):
    def test_windows_lock_is_self_contained_and_matches_root(self):
        folder = Path(__file__).resolve().parent
        lines = (folder / "requirements-windows.lock.txt").read_text(encoding="utf-8").splitlines()
        pins = [line for line in lines if line and not line.startswith("#")]
        self.assertTrue(pins and all("==" in line and not line.startswith("-") for line in pins))
        self.assertEqual(len(pins), len({line.split("==")[0] for line in pins}))
        direct = folder.parents[1] / "requirements.txt"
        if direct.exists():  # The two-folder submission deliberately omits the root.
            for line in direct.read_text(encoding="utf-8").splitlines():
                if line and not line.startswith("#"):
                    self.assertIn(line, pins)


class SkillIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.entry = self.root / "skill/SKILL.md"
        self.guide = self.root / "skill/references/작성 규칙.md"
        self.raw = self.root / "experiment/result.csv"
        self.manifest = self.root / integrity.MANIFEST
        self.guide.parent.mkdir(parents=True)
        self.raw.parent.mkdir()
        self.guide.write_bytes(b"fixture")
        self.raw.write_bytes(b"score\n1\n")
        self.entry.write_text(
            "[규칙](references/작성%20규칙.md#mark) [원자료](../experiment/result.csv)\n"
            "\x60experiment/result.csv\x60 \x60skill/references/작성 규칙.md\x60\n"
            "[URL](https://example.invalid/unused) \x60report/audit/run/delivery.json\x60\n",
            encoding="utf-8")
        rows = [dict(path=p.relative_to(self.root).as_posix(),
                     sha256=hashlib.sha256(p.read_bytes()).hexdigest(), note="preserved")
                for p in (self.entry, self.raw, self.guide)]
        self.manifest.write_text(json.dumps(dict(schema_version=1, files=rows, workflow=["test"])),
                                 encoding="utf-8")

    def test_read_only_checks_urls_relative_links_and_output_locations(self):
        initial = self.manifest.read_bytes()
        result = integrity.check_skill(self.root)
        self.assertEqual((result["skill_files"], result["references"]), (2, 4))
        self.assertEqual(initial, self.manifest.read_bytes())
        self.assertEqual(integrity.sync_skill(self.root)["status"], "clean")
        self.assertEqual(initial, self.manifest.read_bytes())

    def test_author_refresh_changes_only_skill_and_preserves_metadata(self):
        initial = self.manifest.read_bytes()
        self.entry.write_text("updated", encoding="utf-8")
        (self.root/"skill/helper.py").write_bytes(b"# new")
        with self.assertRaisesRegex(ValueError, "SKILL.md.*helper.py"):
            integrity.check_skill(self.root)
        self.assertEqual(initial, self.manifest.read_bytes())
        result = integrity.sync_skill(self.root)
        self.assertEqual(result["updated"], ["skill/SKILL.md", "skill/helper.py"])
        self.assertEqual(integrity.check_skill(self.root)["status"], "clean")
        updated = json.loads(self.manifest.read_bytes())
        self.assertEqual(updated["files"][1], json.loads(initial)["files"][1])
        self.assertEqual(updated["files"][0]["note"], "preserved")
        self.assertEqual(updated["workflow"], ["test"])

    def test_missing_skill_is_never_unpinned(self):
        initial = self.manifest.read_bytes()
        self.guide.unlink()
        for check in (integrity.check_skill, integrity.sync_skill):
            with self.assertRaisesRegex(ValueError, "missing pinned"):
                check(self.root)
        self.assertEqual(initial, self.manifest.read_bytes())

    def test_author_sync_refuses_to_cover_evidence_drift(self):
        initial = self.manifest.read_bytes()
        self.entry.write_bytes(b"new skill")
        self.raw.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "experiment evidence"):
            integrity.sync_skill(self.root)
        self.raw.unlink()
        with self.assertRaisesRegex(ValueError, "experiment evidence"):
            integrity.sync_skill(self.root)
        self.assertEqual(initial, self.manifest.read_bytes())

    def test_broken_or_out_of_scope_references_fail_before_pinning(self):
        initial = self.manifest.read_bytes()
        for entry in ("[mistyped](../experiment/Result.csv)", "[escape](../../other.md)",
                      "[report](../report/old.docx)", "\x60skill/absent.md\x60",
                      "\x60experiment/missing.csv\x60", "[external](C:/machine/local.txt)"):
            with self.subTest(entry=entry):
                self.entry.write_text(entry, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Broken skill"):
                    integrity.sync_skill(self.root)
        self.assertEqual(initial, self.manifest.read_bytes())

    def test_duplicate_and_traversal_pins_refused(self):
        data = json.loads(self.manifest.read_bytes())
        for key in ("experiment/result.csv", "skill/../experiment/result.csv"):
            with self.subTest(key=key):
                rows = [*data["files"], dict(path=key, sha256="0"*64)]
                self.manifest.write_text(json.dumps(dict(data, files=rows)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
                    integrity.check_skill(self.root)

    def test_runtime_caches_do_not_change_inputs(self):
        cache = self.root/"skill/scripts/__pycache__"
        cache.mkdir(parents=True)
        (cache/"test.pyc").write_bytes(b"cache")
        self.assertEqual(integrity.check_skill(self.root)["status"], "clean")


if __name__ == "__main__":
    unittest.main()
