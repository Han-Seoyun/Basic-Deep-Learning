"""Regression tests for model-attributed screening counts. No network or DOCX output."""
import importlib.util
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    "scientific_count_checks", Path(__file__).with_name("submission_checks.py"))
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


class ScientificCountClaims(unittest.TestCase):
    def test_order_claim_accepts_word_order_and_korean_count_units(self):
        for text in (
            "유사도 기준을 먼저 적용하면 AttentiveFP에서 20개 중 15개가 남았다.",
            "AttentiveFP에서는 20개 중 15건이 남았다. 유사도 기준을 먼저 적용한 순서였다.",
            "15종이 AttentiveFP Pareto set에 남았으며 유사도를 우선 적용한 결과다.",
            "With similarity applied first, 15 compounds remained under AttentiveFP.",
        ):
            with self.subTest(text=text):
                errors = []
                checks._reject_misattributed_counts(text, errors)
                self.assertEqual(errors, [])

    def test_order_claim_rejects_swaps_duplicates_and_unrelated_counts(self):
        cases = (
            "유사도 기준을 먼저 적용하면 AttentiveFP 16개, ExtraTrees 15개가 남았다.",
            "유사도 기준을 먼저 적용하면 AttentiveFP와 ExtraTrees가 각각 15개씩 남았다.",
            "With similarity first, AttentiveFP retained 16 candidates and ExtraTrees retained 15.",
        )
        for text in cases:
            with self.subTest(text=text):
                errors = []
                checks._reject_misattributed_counts(text, errors)
                self.assertTrue(errors)

    def test_ablation_counts_require_the_correct_model(self):
        good = "단독 선별에서 AttentiveFP는 9,693개, ExtraTrees는 15,901개였다."
        errors = []
        checks._reject_misattributed_counts(good, errors)
        self.assertEqual(errors, [])

        for bad in (
            "단독 선별에서 AttentiveFP는 15,901개, ExtraTrees는 9,693개였다.",
            "AttentiveFP와 ExtraTrees의 단독 선별 결과는 각각 9,693개였다.",
        ):
            with self.subTest(text=bad):
                errors = []
                checks._reject_misattributed_counts(bad, errors)
                self.assertTrue(errors)

    def test_explicit_wrong_narrative_is_rejected_without_word_order_dependency(self):
        for bad in (
            "유사도를 먼저 적용하면 AttentiveFP는 16개, ExtraTrees는 15개가 남았다.",
            "ExtraTrees 단독 선별은 9,693개이고 AttentiveFP 단독 선별은 15,901개다.",
        ):
            errors = []
            checks._reject_misattributed_counts(bad, errors)
            self.assertTrue(errors, bad)
        errors = []
        checks._reject_misattributed_counts(
            "AttentiveFP는 20개 중 15건이었다. 유사도를 먼저 적용한 결과다.", errors)
        self.assertEqual(errors, [])

    def test_full_audit_ignores_other_scopes_but_rejects_swapped_initial_counts(self):
        import test_final_flow as fixture_module
        fixture = fixture_module.FinalFlow()
        fixture.setUp()
        base = fixture.data["sections"][1]["paragraphs"][0]
        fixture.data["sections"][1]["paragraphs"][0] = base.replace(
            "유사도 선적용 순서는 15개와 16개로 후보 수에 영향을 줬다.",
            "먼저 대조군 15개를 수집했다. 선별 순서가 결과에 영향을 줬다.")
        result = fixture_module.r.checks.audit(fixture.data,fixture.b["facts"],fixture.b["citations"])
        self.assertTrue(result["passed"], result)  # Sensitivity need not be repeated in the conclusion.
        for valid in (
            " AttentiveFP Pareto 우선 결과는 유사도 0.40에서 1개였다.",
            " 후속 유사도 우선 AttentiveFP 결과는 8개였다.",
            " 후속 Pareto 우선 AttentiveFP 결과는 7개였다.",
            " 시험집합 단독 선별에서 AttentiveFP 244개, ExtraTrees 210개였다.",
            " 유사도 분석의 전체 Pareto 집합은 433개였다.",
        ):
            fixture.data["sections"][1]["paragraphs"][0] = base + valid
            result = fixture_module.r.checks.audit(
                fixture.data, fixture.b["facts"], fixture.b["citations"])
            self.assertEqual(result["errors"], [], valid)
        for wrong, label in (
            (" 후속 유사도 우선 AttentiveFP 결과는 7개였다.", "선별 순서 민감도"),
            (" 후속 Pareto 우선 ExtraTrees 결과는 7개였다.", "선별 순서 민감도"),
            (" 시험집합 단독 선별에서 AttentiveFP 9,693개였다.", "추가 검증 수치 연결 오류"),
            (" 유사도 우선 순서는 AttentiveFP 17개, ExtraTrees 17개였다.", "선별 순서 민감도"),
            (" 유사도를 먼저 적용하면 AttentiveFP 15개, ExtraTrees 15개였다.", "선별 순서 민감도"),
            (" 유사도를 먼저 적용하면 AttentiveFP 16개, ExtraTrees 15개가 남았다.",
             "선별 순서 민감도"),
            (" With similarity first, AttentiveFP retained 16 candidates and ExtraTrees retained 15.",
             "선별 순서 민감도"),
            (" 단독 선별에서 AttentiveFP 15,901개, ExtraTrees 9,693개였다.",
             "단독 선별"),
        ):
            fixture.data["sections"][1]["paragraphs"][0] = base + wrong
            result = fixture_module.r.checks.audit(
                fixture.data, fixture.b["facts"], fixture.b["citations"])
            self.assertTrue(any(label in error for error in result["errors"]), wrong)


if __name__ == "__main__":
    unittest.main()
