"""Focused regression tests for high-impact report labels and units."""
import importlib.util
from pathlib import Path
import unittest


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qa = load("submission_checks")


class PrecisionClaimTests(unittest.TestCase):
    def setUp(self):
        self.facts = {
            "course": {"holdout_enrichment": {"models": {
                "AttentiveFP": [[1, 3, 3, 1.304, 1.2, 1.4, False],
                                [5, 13, 13, 1.304, 1.1, 1.4, False],
                                [10, 26, 24, 1.204, 0.9, 1.3, False]],
            }}},
            "decision_evidence": {
                "candidate_comparison": {
                    "CHEMBL4931814": {"PAMPA_NCATS": 0.98354,
                                      "CYP3A4_inhibition_score": 0.05115,
                                      "CYP2D6_inhibition_score": 0.02009},
                    "CHEMBL5952135": {"PAMPA_NCATS": 0.951,
                                      "CYP3A4_inhibition_score": 0.071,
                                      "CYP2D6_inhibition_score": 0.031},
                },
                "stereo_sensitivity": {
                    "AttentiveFP": {"any_isomer_above_6": 125,
                                    "all_isomers_above_6": 119,
                                    "threshold_crossings": 6},
                    "chiral_ExtraTrees": {"any_isomer_above_6": 84,
                                          "all_isomers_above_6": 82,
                                          "threshold_crossings": 2},
                },
                "reference_observed_pIC50": {
                    "CHEMBL38434": {"name": "brequinar", "median": 8.1138},
                    "CHEMBL973": {"name": "teriflunomide", "median": 6.4717},
                },
            },
            "posthoc": {"candidate_context": {"original_contrasts": [
                {"id": "M2M_0001", "Solubility_AqSolDB": -0.13197}
            ]}},
        }

    def errors(self, sentence):
        errors = []
        qa.check_precision_claims([("문단", sentence)], self.facts, errors)
        return errors

    def test_front_membership_and_parent_scaffold_units(self):
        d = self.facts["decision_evidence"]
        d["scaffold_units"] = dict(distinct_nonempty_scaffold_types=104, molecules_sharing_parent_scaffold=104)
        d["pareto_explanation"] = {"candidates":{"CHEMBL5952135":dict(dominating_compounds=8,dominators_on_first_front=7)}}
        self.assertTrue(self.errors("동일 scaffold 104종이다."))
        self.assertFalse(self.errors("서로 다른 scaffold 104종과 부모와 동일한 scaffold를 가진 분자 104개다."))
        self.assertTrue(self.errors("대안을 지배한 8개 물질이 먼저 남아 대안이 제외되었다."))
        self.assertFalse(self.errors("대안을 지배한 8개 물질 중 7개가 첫 Pareto 집합에 남았다."))

    def test_enrichment_uses_percent_and_correct_denominator(self):
        self.assertFalse(self.errors("AttentiveFP 상위 1%는 3/3이고 EF는 1.304다."))
        self.assertIn("개수로", str(self.errors("AttentiveFP 상위 1개는 3/3이고 EF는 1.304다.")))
        self.assertIn("24/26", str(self.errors("AttentiveFP 상위 10%는 24/25이고 EF는 1.204다.")))
        self.assertFalse(self.errors("CNNscore 상위 5개에서 3/5가 기하 검사를 통과했다."))

    def test_stereo_scope_is_local_to_each_count(self):
        self.assertFalse(self.errors("입체 분석 AttentiveFP pIC50 6 초과 기준 교차 6개다."))
        self.assertTrue(self.errors("입체 분석 AttentiveFP pIC50 6 초과 기준 교차 5개다."))
        pair = "입체 분석 ExtraTrees에서 한 이성질체가 pIC50 6을 초과하는 화합물 84개, 모든 이성질체가 6을 초과하는 화합물 82개다."
        self.assertFalse(self.errors(pair))
        self.assertTrue(self.errors(pair.replace("82개", "84개")))
        self.assertTrue(self.errors(pair.replace("84개", "82개")))

    def test_stereo_crossing_is_not_above_threshold_count(self):
        self.assertFalse(self.errors("AttentiveFP에서 pIC50 6 기준을 가로지르는 화합물은 6개다."))
        self.assertFalse(self.errors("입체 분석에서 AttentiveFP의 하나 이상 이성질체가 pIC50 6을 넘는 화합물은 125개다."))
        self.assertFalse(self.errors("입체 분석에서 AttentiveFP의 모든 이성질체가 pIC50 6을 넘는 화합물은 119개다."))
        self.assertFalse(self.errors("AttentiveFP에서 pIC50 6을 넘는 구조가 6개다."))
        self.assertIn("125개", str(self.errors("입체 분석에서 AttentiveFP로 pIC50 6을 넘는 화합물은 6개다.")))
        self.assertIn("threshold crossing 0개", str(self.errors(
            "입체 분석에서 우선 7개 중 입체 미지정은 2개이고 pIC50 6 초과는 0개다.")))
        self.assertFalse(self.errors("입체 분석에서 우선 7개 중 threshold crossing은 0개다."))

    def test_reference_observation_scale(self):
        self.assertFalse(self.errors("brequinar 관측 pIC50 중앙값은 8.1138이다."))
        self.assertIn("관측 pIC50", str(self.errors("brequinar IC50 중앙값은 8.1138이다.")))
        self.assertIn("관측 pIC50", str(self.errors("teriflunomide IC50 중앙값은 6.4717이다.")))
        self.assertFalse(self.errors("brequinar IC50 자료는 assay별로 다르고 pIC50 범위는 7.4~9.3188이다."))

    def test_delta_logs_is_checked_as_delta(self):
        self.assertFalse(self.errors("M2M_0001의 ΔlogS는 −0.13197이다."))
        self.assertFalse(self.errors("M2M_0001의 logS 차이는 -0.132다."))
        self.assertIn("ΔlogS", str(self.errors("M2M_0001의 ΔlogS는 −1.585다.")))

    def test_optional_absorption_metabolism_values(self):
        self.assertFalse(self.errors("CHEMBL4931814의 PAMPA 예측값은 0.98354다."))
        self.assertFalse(self.errors("흡수와 대사는 별도 보조 예측으로 해석했다."))
        self.assertIn("PAMPA", str(self.errors("CHEMBL4931814의 PAMPA 예측값은 0.123이다.")))
        self.assertIn("CYP3A4", str(self.errors("CHEMBL4931814의 CYP3A4 억제 점수는 0.91이다.")))
        self.assertIn("CYP2D6", str(self.errors("CHEMBL4931814의 CYP2D6 inhibition score는 0.82다.")))


if __name__ == "__main__":
    unittest.main()
