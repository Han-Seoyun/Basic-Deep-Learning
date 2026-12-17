"""Offline regression tests for the independent-holdout ranking study."""
import importlib.util
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import numpy as np


SPEC = importlib.util.spec_from_file_location(
    "ranking_study", Path(__file__).with_name("ranking_study.py"))
study = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(study)


class RankingStudyTests(unittest.TestCase):
    def test_enrichment_uses_ceiling_and_deterministic_tie_rule(self):
        labels = np.array([1, 0, 1, 0, 1], dtype=bool)
        scores = np.array([0.9, 0.9, 0.8, 0.2, 0.1])
        ids = np.array(["B", "A", "C", "D", "E"])
        metric = study.enrichment(labels, scores, ids, 0.2)
        self.assertEqual(metric["k_ceiling"], 1)
        self.assertEqual(metric["selected_ids"], ["A"])
        self.assertEqual(metric["hits"], 0)
        self.assertTrue(metric["boundary_tie_crosses_cutoff"])
        self.assertEqual(metric["EF"], 0)

    def test_official_holdout_and_outputs_are_complete(self):
        data = study.load_holdout()
        summary, metrics, rankings = study.analyse(data)
        self.assertEqual((len(data), data.chembl_id.nunique()), (253, 253))
        self.assertEqual(len(metrics), len(study.MODELS) * len(study.FRACTIONS))
        self.assertEqual(len(rankings), len(data) * len(study.MODELS))
        self.assertEqual(summary["test_n"], 253)
        self.assertEqual(set(summary["models"]), set(study.MODELS))
        self.assertTrue((metrics.EF_bootstrap_low <= metrics.EF).all())
        self.assertTrue((metrics.EF <= metrics.EF_bootstrap_high).all())

    def test_generate_and_verify_in_temporary_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            # Exercise the non-Windows line separator even when tested on Windows.
            with patch("os.linesep", "\n"):
                study.write_outputs(target)
            for filename in ("enrichment_metrics.csv", "test_rankings.csv", "summary.json"):
                raw = (target / filename).read_bytes()
                self.assertIn(b"\r\n", raw, filename)
                self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), filename)
                if filename.endswith(".csv"):
                    self.assertEqual(raw, (study.OUT / filename).read_bytes(), filename)
            summary = __import__("json").loads((target / "summary.json").read_text(encoding="utf-8"))
            for filename, digest in summary["artifacts"].items():
                self.assertEqual(study.sha256(target / filename), digest)
            image_module = __import__("PIL.Image", fromlist=["Image"])
            with image_module.open(target / "holdout_enrichment.png") as image:
                self.assertGreaterEqual(image.width, 1900)
                self.assertGreaterEqual(image.height, 1000)

    def test_renderer_metadata_is_not_a_scientific_replay_failure(self):
        base = {"test_n": 253, "models": {"A": {"EF": 1.2}},
                "software": {"matplotlib": "3.10.8"}, "artifacts": {"figure": "a"}}
        version_only = {**base, "software": {"matplotlib": "future"},
                        "artifacts": {"figure": "b"}}
        self.assertEqual(study.scientific_summary(base), study.scientific_summary(version_only))
        changed = {**version_only, "models": {"A": {"EF": 1.1}}}
        self.assertNotEqual(study.scientific_summary(base), study.scientific_summary(changed))


if __name__ == "__main__":
    unittest.main()
