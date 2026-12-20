import json
import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skill" / "scripts" / "course_trace.py"
OUTPUT = ROOT / "experiment" / "selection_trace" / "course_trace.json"


class CourseTraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("course_trace", SCRIPT)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)
        cls.data = json.loads(OUTPUT.read_text(encoding="utf-8"))

    def test_candidate_is_linked_through_initial_selection(self):
        trace = self.data["candidate_trace"]
        self.assertEqual(trace["id"], "CHEMBL4931814")
        self.assertEqual(trace["state_id"], "CHEMBL4931814_s1")
        self.assertEqual([row[0] for row in trace["stages"]], list(range(1, 13)))
        self.assertEqual(trace["stages"][10][3], 1)

    def test_failure_and_exclusion_units_are_separate(self):
        audit = self.data["failures_and_exclusions"]
        self.assertEqual(audit["gnina_sanitization"]["failed_states"], 6)
        self.assertEqual(audit["gnina_sanitization"]["failed_poses"], 54)
        self.assertEqual(sum(audit["structure_exclusions"].values()), 10204)

    def test_target_and_mol2mol_counts(self):
        target = self.data["target_and_structure"]
        generated = self.data["mol2mol_evaluation"]
        self.assertEqual((target["uniprot"], target["pdb"]), ("Q02127", "6J3B"))
        self.assertEqual(generated["unique_nonparent"], 262)
        self.assertEqual(generated["murcko_scaffolds"], 104)
        self.assertEqual(generated["evaluation_counts"]["exploratory_hit"]["molecules"], 7)

    def test_output_is_compact_and_has_bound_sources(self):
        text = OUTPUT.read_text(encoding="utf-8")
        self.assertEqual(self.data, self.module.build(ROOT))
        failures = self.data["failures_and_exclusions"]
        self.assertEqual(sum(failures["preparation_exclusion_reasons"].values()), 87)
        self.assertEqual(failures["input_failure_messages"], {"Empty or invalid SMILES": 15})
        self.assertIn("experiment/selection_trace/trace.csv", text)
        self.assertIn("experiment/analogue_evaluation/analogue_results.csv", text)


if __name__ == "__main__":
    unittest.main()
