"""Regression tests for the 07 report validation boundary."""
import copy
import importlib.util
from pathlib import Path
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qa = load("submission_checks_style07", HERE / "submission_checks.py")
citations = load("citation_guard_style07", HERE / "citation_guard.py")
source_facts = load("source_facts_style07", HERE / "source_facts.py")


class Style07RegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = source_facts.build_facts(ROOT)

    def test_scientific_scope_and_transliterated_terms_are_advisory(self):
        blocks = [
            ("그림 해석", "bootstrap 구간이 1을 포함해 우열을 단정하지 않는다."),
            ("문단", "스캐폴드 홀드아웃과 도킹 결과를 비교했다."),
            ("문단", "이 분석은 사후 비교이며 모델 재선정에 쓰지 않는다."),
        ]
        errors, warnings = [], []
        qa.check_text(blocks, errors, warnings)
        self.assertEqual(errors, [])
        self.assertTrue(any("직접적인 연구 범위" in warning for warning in warnings), warnings)
        self.assertTrue(any("원어 사용" in warning for warning in warnings), warnings)

    def test_oof_metric_is_not_checked_as_held_out_test_metric(self):
        errors = []
        qa.check_quantities(
            [("검증", "AttentiveFP의 scaffold 5-fold OOF RMSE는 0.973이다.")],
            self.facts, errors)
        self.assertEqual(errors, [])

        qa.check_quantities(
            [("시험", "AttentiveFP의 시험 RMSE는 0.973이다.")],
            self.facts, errors)
        self.assertTrue(any("AttentiveFP RMSE" in error for error in errors), errors)

    def test_expanded_initial_audit_table_accepts_extra_columns_and_checks_exclusions(self):
        required = qa.evidence_tables(self.facts)
        _, _, rows = required[0]
        expanded_rows = []
        for stage, count, _criteria in rows:
            if qa.re.search(r"실패|(?:처리\s*)?제외$", stage):
                expanded_rows.append([stage, "개", count, 0, count, "frozen evidence"])
            else:
                expanded_rows.append([stage, "개", count, count, 0, "frozen evidence"])
        expanded = {
            "columns": ["단계", "단위", "입력", "유지", "제외", "근거"],
            "rows": expanded_rows,
        }
        follow = {"columns": required[1][1], "rows": copy.deepcopy(required[1][2])}
        errors = []
        qa.check_tables([expanded, follow], self.facts, errors)
        self.assertEqual(errors, [])

        expanded["rows"][0][4] = 1
        qa.check_tables([expanded, follow], self.facts, errors)
        self.assertTrue(any("제외 수 산술 불일치" in error for error in errors), errors)

        expanded["rows"][0][4] = 0
        expanded["rows"][7][3] += 1
        errors = []
        qa.check_tables([expanded, follow], self.facts, errors)
        self.assertTrue(any("단계 값" in error for error in errors), errors)

    def test_unused_reference_is_advisory_but_invalid_number_is_error(self):
        refs = ["[1] A https://example.org/a", "[2] B https://example.org/b"]
        errors, warnings = [], []
        qa.check_references("근거 [1].", refs,
                            ["https://example.org/a", "https://example.org/b"],
                            errors, warnings)
        self.assertEqual(errors, [])
        self.assertTrue(any("사용하지 않은 참고문헌" in warning for warning in warnings))

        errors, warnings = [], []
        qa.check_references("근거 [3].", refs,
                            ["https://example.org/a", "https://example.org/b"],
                            errors, warnings)
        self.assertTrue(any("범위를 벗어남" in error for error in errors), errors)

    def test_wrong_source_is_explicit_and_still_fatal(self):
        registered = {
            "GNINA (McNutt et al.)": "https://doi.org/10.1186/s13321-021-00522-2",
            "secondary": "https://example.org/secondary",
        }
        sections = [{"paragraphs": []}, {"paragraphs": [
            "[1] GNINA McNutt https://doi.org/10.1186/s13321-021-00522-2",
            "[2] secondary https://example.org/secondary",
        ]}]
        errors = []
        citations.check(
            [("문단", "GNINA CNNscore로 docking pose를 평가했다 [2].")],
            sections, registered, errors)
        self.assertTrue(any("잘못된 source 인용" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
