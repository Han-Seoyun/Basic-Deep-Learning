"""Focused tests for the independently recalculated Solar fact contract."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


MODULE = Path(__file__).with_name("source_facts.py")
SPEC = importlib.util.spec_from_file_location("source_facts", MODULE)
facts_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(facts_module)
ROOT = MODULE.parents[3]


class SourceFactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = facts_module.build_facts(ROOT)

    def test_exact_activity_gate_rejects_previous_bad_example(self):
        self.assertFalse(facts_module.activity_eligible(6.2, 5.8))
        self.assertTrue(facts_module.activity_eligible(6.2, 6.0))
        self.assertFalse(facts_module.activity_eligible(7.6, 6.0))

    def test_model_directions_and_shared_test_set(self):
        models = self.facts["model_evaluation"]["models"]
        self.assertEqual({m["test_n"] for m in models.values()}, {253})
        self.assertLess(models["ECFP_ExtraTrees"]["RMSE"], models["AttentiveFP"]["RMSE"])
        self.assertGreater(models["ECFP_ExtraTrees"]["R2"], models["AttentiveFP"]["R2"])

    def test_screening_stages_are_not_collapsed(self):
        screening = self.facts["screening"]
        self.assertEqual(screening["activity_gate"]["retained"], 2596)
        self.assertEqual(screening["pareto_input_parents"], 2507)
        self.assertEqual(screening["pareto_sets"]["six_objective_pareto_set"], 433)
        self.assertEqual(screening["final_priority_after_similarity_and_agreement"], ["CHEMBL4931814"])

    def test_candidate_structure_uses_atom_level_rdkit_facts(self):
        structure = self.facts["final_candidate"]["RDKit_structure"]
        self.assertEqual((structure["ring_nitrogen_atoms"], structure["ring_oxygen_atoms"]), (3, 0))
        self.assertEqual(structure["stereocenters"], 1)
        self.assertTrue(structure["fluorophenoxy_substructure"])
        self.assertIn("Do not infer", structure["naming_rule"])

    def test_standard_and_supplementary_docking_are_separate(self):
        analogue = self.facts["post_selection_Mol2Mol"]
        self.assertEqual(analogue["standard_docking"], {"molecules": 259, "scaffolds": 103})
        self.assertEqual(analogue["supplementary_docking"], {"molecules": 2, "scaffolds": 2})
        self.assertEqual(analogue["all_docking_available"], {"molecules": 261, "scaffolds": 104})

    def test_recorded_summary_disagreement_fails_closed(self):
        original = facts_module._load_json

        def changed(path):
            value = original(path)
            if path.as_posix().endswith("analogue_evaluation/summary.json"):
                value["dock_status"]["standard"] = 258
            return value

        with patch.object(facts_module, "_load_json", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "standard docking count"):
                facts_module.build_facts(ROOT)


if __name__ == "__main__":
    unittest.main()
