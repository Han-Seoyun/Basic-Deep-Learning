"""Network-free regression tests for the final-candidate selection trace."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    "selection_trace", Path(__file__).with_name("selection_trace.py"))
trace = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(trace)


class SelectionTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stages, cls.candidate, cls.summary = trace.calculate()

    def test_counts_and_units_are_conserved(self):
        self.assertEqual(len(self.stages), 15)
        for row in self.stages:
            self.assertEqual(row["input"], row["retained"] + row["failed"] + row["excluded"], row)
        by_name = {row["stage"]: row for row in self.stages}
        self.assertEqual(by_name["3D_structure_preparation"]["retained"], 2509)
        self.assertEqual(by_name["GNINA_parent_aggregation"]["retained"], 2507)
        self.assertEqual(by_name["six_objective_Pareto"]["retained"], 433)
        self.assertEqual(by_name["candidate_conditioned_Mol2Mol"]["retained"], 262)
        self.assertEqual(by_name["analogue_six_objective_Pareto"]["retained"], 65)
        self.assertEqual(by_name["analogue_similarity_filter"]["retained"], 7)

    def test_candidate_identity_and_predictions(self):
        self.assertEqual(self.candidate["id"], "CHEMBL4931814")
        self.assertEqual(self.candidate["state_id"], "CHEMBL4931814_s1")
        self.assertAlmostEqual(self.candidate["AttentiveFP_pIC50"], 6.541109085083008)
        self.assertAlmostEqual(self.candidate["ExtraTrees_pIC50"], 6.494665405161445)
        self.assertTrue(self.candidate["final_priority"])

    def test_denominator_contract_is_explicit(self):
        text = " ".join(self.summary["denominator_rules"])
        for token in ("2,509", "2,507", "262", "parent", "states"):
            self.assertIn(token, text)
        self.assertEqual(self.summary["key_counts"]["analogue_exploratory_hits"], 7)
        self.assertEqual(self.summary["key_counts"]["Mol2Mol_Murcko_scaffolds"], 104)
        self.assertEqual(self.summary["key_counts"]["Pareto_Murcko_scaffolds"], 29)
        self.assertEqual(self.summary["key_counts"]["exploratory_hit_Murcko_scaffolds"], 3)

    def test_verify_rejects_changed_archive(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(trace, "OUT", Path(folder)):
            trace.main([])
            trace.main(["--verify"])
            (Path(folder) / "candidate.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(SystemExit):
                trace.main(["--verify"])


if __name__ == "__main__":
    unittest.main()
