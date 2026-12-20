"""Regression tests for the compact, source-calculated decision evidence."""
import importlib.util
from pathlib import Path
import unittest


MODULE = Path(__file__).with_name("source_facts.py")
SPEC = importlib.util.spec_from_file_location("source_facts_decision", MODULE)
facts_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(facts_module)
CHECK_SPEC = importlib.util.spec_from_file_location(
    "submission_checks_decision", MODULE.with_name("submission_checks.py"))
checks_module = importlib.util.module_from_spec(CHECK_SPEC)
CHECK_SPEC.loader.exec_module(checks_module)
ROOT = MODULE.parents[3]


class DecisionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = facts_module.build_facts(ROOT)["decision_evidence"]

    def test_absorption_and_metabolism_are_auxiliary_predictions(self):
        pair = self.evidence["candidate_comparison"]
        self.assertEqual(set(pair), {"CHEMBL4931814", "CHEMBL5952135"})
        self.assertAlmostEqual(pair["CHEMBL4931814"]["PAMPA_NCATS"], 0.9835411310)
        self.assertAlmostEqual(pair["CHEMBL4931814"]["CYP3A4_inhibition_score"], 0.0511475205)
        self.assertAlmostEqual(pair["CHEMBL4931814"]["CYP2D6_inhibition_score"], 0.0200921968)
        self.assertIn("not initial selection gates", pair["CHEMBL4931814"]["role"])

    def test_candidate_metrics_preserve_model_and_docking_directions(self):
        pair = self.evidence["candidate_comparison"]
        primary, alternative = pair["CHEMBL4931814"], pair["CHEMBL5952135"]
        self.assertGreater(primary["CNNscore"], alternative["CNNscore"])
        self.assertLess(primary["CNNaffinity"], alternative["CNNaffinity"])
        self.assertAlmostEqual(primary["ChemBERTa_pIC50"], 6.108694)
        self.assertAlmostEqual(alternative["ChemBERTa_pIC50"], 7.209571)
        self.assertAlmostEqual(primary["activity_model_gap"], 0.0464436799)
        self.assertAlmostEqual(alternative["activity_model_gap"], 0.9125725135)
        self.assertAlmostEqual(primary["logP"], 2.8935)
        self.assertAlmostEqual(alternative["logP"], 3.3364)

    def test_model_roles_and_device_timings_are_source_bound(self):
        roles = self.evidence["model_roles"]
        self.assertIn("primary activity gate", roles["AttentiveFP ensemble"])
        self.assertIn("independent representation gate", roles["ECFP ExtraTrees"])
        timings = self.evidence["resource_inference_seconds"]
        self.assertAlmostEqual(timings["cpu"]["ECFP ExtraTrees"], 0.08957639997)
        self.assertAlmostEqual(timings["cuda"]["Chemprop D-MPNN"], 0.02448520000)

    def test_counts_bind_to_their_populations(self):
        units = self.evidence["scaffold_units"]
        self.assertEqual(units["distinct_nonempty_scaffold_types"], 104)
        self.assertEqual(units["molecules_sharing_parent_scaffold"], 104)
        self.assertEqual(units["singleton_scaffold_types"], 90)
        alt = self.evidence["pareto_explanation"]["candidates"]["CHEMBL5952135"]
        self.assertEqual((alt["dominating_compounds"],alt["dominators_on_first_front"]), (8,7))

    def test_score_differences_are_primary_minus_alternative(self):
        diff = self.evidence["primary_minus_alternative_ADMET"]
        self.assertAlmostEqual(diff["PAMPA_NCATS"], 0.4463579059)
        self.assertAlmostEqual(diff["CYP3A4_inhibition_score"], 0.0297081316)
        self.assertAlmostEqual(diff["CYP2D6_inhibition_score"], -0.0216837972)

    def test_adme_table_is_three_rows_and_source_rounded(self):
        facts = {"decision_evidence": self.evidence}
        table = checks_module.adme_table(facts)
        self.assertEqual(table["columns"],
                         ["보조 예측", "CHEMBL4931814", "CHEMBL5952135", "우선−대안"])
        self.assertEqual(table["rows"], [
            ["PAMPA_NCATS", "0.9835", "0.5372", "+0.4464"],
            ["CYP3A4 억제", "0.0511", "0.0214", "+0.0297"],
            ["CYP2D6 억제", "0.0201", "0.0418", "-0.0217"],
        ])
        self.assertIsNone(checks_module.adme_table({}))

    def test_pareto_explanation_distinguishes_cutoff_from_dominance(self):
        evidence = self.evidence["pareto_explanation"]
        self.assertEqual(evidence["population"], 2507)
        primary = evidence["candidates"]["CHEMBL4931814"]
        alternative = evidence["candidates"]["CHEMBL5952135"]
        self.assertTrue(primary["passes_similarity_cutoff"])
        self.assertTrue(alternative["passes_similarity_cutoff"])
        self.assertEqual(primary["dominating_compounds"], 0)
        self.assertEqual(alternative["dominating_compounds"], 8)
        self.assertAlmostEqual(alternative["max_dominator_similarity"], 2 / 7)
        forward = evidence["pareto_then_similarity"]
        self.assertEqual(forward["AttentiveFP"]["winner_ids"], ["CHEMBL4931814"])
        self.assertEqual(forward["ExtraTrees"]["winner_ids"], ["CHEMBL5952135"])
        reverse = evidence["similarity_then_pareto"]
        self.assertEqual(reverse["AttentiveFP"]["retained"], 15)
        self.assertTrue(reverse["AttentiveFP"]["includes_priority"])
        self.assertTrue(reverse["AttentiveFP"]["includes_alternative"])

    def test_stereo_counts_crossings_separately_from_above_threshold(self):
        stereo = self.evidence["stereo_sensitivity"]
        self.assertEqual(stereo["AttentiveFP"], {
            "any_isomer_above_6": 125,
            "all_isomers_above_6": 119,
            "threshold_crossings": 6,
        })
        self.assertEqual(stereo["chiral_ExtraTrees"], {
            "any_isomer_above_6": 84,
            "all_isomers_above_6": 82,
            "threshold_crossings": 2,
        })
        for values in stereo["priority_unspecified"].values():
            self.assertGreater(values["AttentiveFP_min"], 6.0)
            self.assertFalse(values["crosses_6"])

    def test_analogue_tradeoff_counts_and_delta_directions(self):
        evidence = self.evidence["analogue_tradeoffs"]
        self.assertEqual(evidence["evaluated"], 7)
        self.assertEqual(evidence["improved_counts"], {
            "AttentiveFP": 5,
            "CNNaffinity": 6,
            "logS": 2,
            "AMES": 5,
            "hERG": 1,
            "DILI": 4,
        })
        self.assertEqual(evidence["improved_all_six"], 0)
        example = evidence["example_M2M_0023_delta"]
        self.assertGreater(example["AttentiveFP_pIC50"], 0)
        self.assertLess(example["logS"], 0)
        self.assertGreater(example["DILI"], 0)

    def test_generation_comparison_is_separate_from_evaluated_analogues(self):
        generation = self.evidence["generation_sets"]
        evaluated = generation["evaluated_original_seeded_Mol2Mol"]
        self.assertEqual((evaluated["requested"], evaluated["valid"], evaluated["unique_nonparent"]),
                         (512, 497, 262))
        self.assertEqual(evaluated["seeds"], [20261215])
        matched = generation["matched_generation_comparison"]
        self.assertEqual(matched["seeds"], [41, 73, 103])
        self.assertAlmostEqual(matched["mol2mol"]["mean_unique_nonparent"], 262.3333333333)
        self.assertAlmostEqual(matched["mol2mol"]["mean_unique_including_parent"], 263.3333333333)

    def test_final_hits_report_connectivity_and_stereochemistry_units(self):
        units = self.evidence["final_analogue_structure_units"]
        self.assertEqual((units["molecules"], units["nonisomeric_connectivities"], units["scaffolds"]),
                         (7, 5, 3))
        self.assertEqual(units["unspecified_stereo_ids"], ["M2M_0001", "M2M_0009"])
        self.assertEqual(units["same_connectivity_as_parent_ids"], ["M2M_0009"])

    def test_reference_values_are_labeled_as_pic50(self):
        references = self.evidence["reference_observed_pIC50"]
        self.assertEqual(references["CHEMBL38434"]["n"], 14)
        self.assertAlmostEqual(references["CHEMBL38434"]["median"], 8.1138391466)
        self.assertEqual(references["CHEMBL973"]["n"], 14)
        self.assertAlmostEqual(references["CHEMBL973"]["median"], 6.4717000119)
        self.assertEqual({row["scale"] for row in references.values()}, {"observed pIC50"})


if __name__ == "__main__":
    unittest.main()
