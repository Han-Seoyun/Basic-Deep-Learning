import csv
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "experiment/model_inventory/course_models.csv"
SCRIPT = ROOT / "skill/scripts/course_models.py"


class CourseModelInventoryTest(unittest.TestCase):
    def test_generated_inventory_is_current_and_traceable(self):
        subprocess.run([sys.executable, "-B", str(SCRIPT), "--check"], check=True)
        with OUTPUT.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 7)
        self.assertEqual(
            list(rows[0]),
            ["id", "model_version", "training", "input", "output_direction", "source"],
        )
        self.assertEqual(len({row["id"] for row in rows}), 7)
        for row in rows:
            self.assertIn(row["id"].split()[0].replace("Frozen", "ChemBERTa"), row["model_version"])
            self.assertTrue(row["model_version"])
            self.assertTrue(row["training"])
            self.assertTrue(row["input"])
            self.assertTrue(row["output_direction"])
            sources = row["source"].split("; ")
            self.assertGreaterEqual(len(sources), 2)
            for source in sources:
                self.assertTrue((ROOT / source).is_file(), source)
            for field in ("model_version", "training", "input", "output_direction"):
                self.assertNotIn(";", row[field])
                self.assertLessEqual(len(row[field]), 38, (row["id"], field, row[field]))

    def test_endpoint_dependent_direction_is_explicit(self):
        with OUTPUT.open(encoding="utf-8", newline="") as handle:
            by_id = {row["id"]: row for row in csv.DictReader(handle)}
        self.assertIn("endpoint별", by_id["ADMET-AI"]["output_direction"])
        self.assertIn("비교 전용", by_id["Frozen ChemBERTa + Ridge"]["output_direction"])
        self.assertIn("비교 전용", by_id["Chemprop D-MPNN"]["output_direction"])


if __name__ == "__main__":
    unittest.main()
