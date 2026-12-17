import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("model_inventory", Path(__file__).with_name("model_inventory.py"))
app = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(app)


class ModelInventoryTests(unittest.TestCase):
    def test_contract_and_checkpoint_evidence(self):
        data = app.build()
        models = {x["model"]: x for x in data["models"]}
        self.assertEqual(len(models), 7)
        self.assertEqual(models["AttentiveFP ensemble"]["checkpoint"]["status"], "included")
        self.assertEqual(len(models["AttentiveFP ensemble"]["checkpoint"]["files"]), 3)
        self.assertEqual(models["ADMET-AI"]["checkpoint"]["status"], "recorded_external_not_submitted")
        self.assertEqual(len(models["ADMET-AI"]["checkpoint"]["recorded_weight_hashes"]), 10)
        self.assertIn("container_digest", models["GNINA"]["software"])
        self.assertEqual(models["REINVENT4"]["checkpoint"]["initial"]["sha256"],
                         models["REINVENT4"]["checkpoint"]["initial_expected_sha256"])

    def test_resource_comparability_is_explicit(self):
        data = app.build()
        measured = [x for x in data["models"] if x["resources"] and
                    x["resources"][0].get("measurement_scope", "").startswith("same frozen")]
        self.assertEqual(len(measured), 4)
        self.assertTrue(all(x["resources"][0]["n"] == 253 for x in measured))
        self.assertIn("must not be compared", data["interpretation"]["resource_scope"])

    def test_submitted_outputs_recompute_exactly(self):
        result = subprocess.run([sys.executable, "-B", "skill/scripts/model_inventory.py", "--verify"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(json.loads(result.stdout)["verified"])


if __name__ == "__main__":
    unittest.main()
