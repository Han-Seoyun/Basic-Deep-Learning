"""Precision regressions for claims backed by course_evidence.json."""
import importlib.util
import json
from pathlib import Path
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checks = load("submission_checks")
citations = load("citation_guard")
COURSE = json.loads((ROOT / "experiment/source_review/course_evidence.json").read_text(encoding="utf-8"))


class CourseClaimTests(unittest.TestCase):
    def check_claims(self, *texts):
        errors, warnings = [], []
        checks.check_course_claims(
            [(f"문단 {i}", text) for i, text in enumerate(texts, 1)],
            {"course": COURSE}, errors, warnings)
        return errors, warnings

    def test_exact_enrichment_claims_pass_and_false_value_blocks(self):
        errors, _ = self.check_claims(
            "AttentiveFP의 Top 5% EF는 1.304였다.",
            "ExtraTrees의 상위 10% EF는 1.154였다.",
            "무작위 baseline에서 EF는 1이었다.",
            "고정 시험집합의 ceiling에서 EF는 1.304였다.")
        self.assertEqual(errors, [])

        errors, _ = self.check_claims("ExtraTrees의 Top 10% EF는 1.304였다.")
        self.assertTrue(any("기준 1.154" in error for error in errors), errors)

    def test_display_precision_and_contrasts(self):
        errors,_ = self.check_claims(
            "AttentiveFP 상위 5% EF는 1.30이었다.",
            "상위 5% ExtraTrees EF는 1.204로 고정 상한 1.304보다 낮았다.",
            "상위 10% ExtraTrees EF는 1.154로 무작위 기준보다 높았다.")
        self.assertEqual(errors,[])
        errors,_ = self.check_claims("AttentiveFP 상위 5% EF는 1.31이었다.")
        self.assertTrue(errors)

    def test_ambiguous_multi_model_ef_sentence_is_not_guessed(self):
        errors, _ = self.check_claims(
            "AttentiveFP와 ExtraTrees의 Top 5% EF는 각각 1.304와 1.204였다.")
        self.assertEqual(errors, [])

    def test_cnnscore_requires_subset_but_only_explicit_false_count_blocks(self):
        errors, warnings = self.check_claims(
            "CHEMBL4931814보다 CNNscore가 높은 구조는 58개였다.")
        self.assertEqual(errors, [])
        self.assertTrue(any("비교 집합" in warning for warning in warnings), warnings)

        errors, warnings = self.check_claims(
            "전체 GNINA-retained 2,507개 중 CHEMBL4931814보다 CNNscore가 높은 구조는 58개였다.",
            "six-objective Pareto set 433개 중 CNNscore가 더 높은 구조는 8개였다.")
        self.assertEqual((errors, warnings), ([], []))

        errors, _ = self.check_claims(
            "Pareto set 433개 중 CNNscore가 더 높은 구조는 58개였다.")
        self.assertTrue(any("기준 8" in error for error in errors), errors)

    def test_style_checks_are_advisory_and_conservative(self):
        long_sentence = (
            "고정 시험집합에서 모델별 순위를 비교하고 동일한 기준으로 후보를 선별했으며 "
            "각 결과의 분모와 동점 처리 규칙을 함께 기록하여 해석 범위를 명확하게 유지하고 "
            "독립적인 계산 결과와 원자료 사이의 일치 여부까지 재실행으로 확인했다.")
        warnings = []
        checks.check_style_advisories(
            [("문단 1", long_sentence), ("문단 2", long_sentence),
             ("문단 3", "EF를 계산했다.")], warnings)
        self.assertTrue(any("긴 문장 반복" in warning for warning in warnings), warnings)
        self.assertTrue(any("EF 첫 사용" in warning for warning in warnings), warnings)

        warnings = []
        checks.check_style_advisories(
            [("문단 1", "농축 계수(enrichment factor, EF)를 계산했다.")], warnings)
        self.assertFalse(any("EF 첫 사용" in warning for warning in warnings), warnings)

    def test_datasail_attribution_is_narrow(self):
        url = "https://doi.org/10.1038/s41467-025-58606-8"
        refs = [{"paragraphs": []}, {"paragraphs": [f"[1] DataSAIL Joeres {url}"]}]

        def guard(text):
            errors = []
            citations.check([("문단", text)], refs, {"DataSAIL": url}, errors)
            return errors

        self.assertEqual(guard("DataSAIL은 similarity leakage 진단에 사용했다 [1]."), [])
        self.assertEqual(guard("DataSAIL로 유사도를 진단하고 Tanimoto 0.40은 자체 기준으로 설정했다 [1]."), [])
        self.assertTrue(any("0.40" in error for error in
                            guard("DataSAIL에서 Tanimoto 0.40 threshold를 도출했다 [1].")))
        self.assertTrue(any("GroupKFold" in error for error in
                            guard("DataSAIL로 scaffold train-test split을 수행했다 [1].")))

    def test_instructions_expose_evidence_without_creating_table_mandate(self):
        facts = load("source_facts").build_facts(ROOT)
        facts["course"] = COURSE
        # citation instructions are appended only for full science bundles; the
        # course claim contract itself must still be present in a minimal bundle.
        prompt = checks.instructions(facts, {})
        self.assertIn('"higher_all": 58', prompt)
        self.assertIn('"ceiling_fixed_sample": 1.304', prompt)
        self.assertIn("별도 표를 만들 의무는 없다", prompt)


if __name__ == "__main__":
    unittest.main()
