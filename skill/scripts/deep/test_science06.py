"""Regression tests for issues observed in report 06.

Run independently with::

    python -B skill/scripts/deep/test_science06.py
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import science_guard as guard  # noqa: E402
import test_science_guard as base  # noqa: E402


class Science06RegressionTests(base.ScienceGuardTests):
    def audit(self, blocks, sections):
        errors: list[str] = []
        guard.check(blocks, sections, {"science_contract": self.contract}, errors)
        return errors

    def test_2507_parent_count_accepts_report_style_population_link(self):
        blocks, sections = self.minimal_document()
        old = (
            "활성 gate는 2,596개였고 3D 준비를 마친 2,509개 모화합물, "
            "3,879개 state를 GNINA docking에 사용했다. "
            "유효 모화합물 2,507개를 Pareto 입력으로 사용했다."
        )
        new = (
            "활성 gate는 2,596개였고 3D 준비를 마친 2,509개 모화합물, "
            "3,879개 state를 GNINA docking에 사용했다. "
            "유효 state 3,873개는 2,507개 모화합물에서 유래했고, "
            "해당 모화합물을 Pareto 분석 입력으로 사용했다."
        )
        mutated = [(loc, text.replace(old, new)) for loc, text in blocks]
        doc = json.loads(json.dumps(sections, ensure_ascii=False))
        doc[0]["paragraphs"] = [text.replace(old, new) for text in doc[0]["paragraphs"]]
        errors = self.audit(mutated, doc)
        self.assertFalse(any("유효 모화합물 2,507개" in error for error in errors), errors)

    def test_2507_as_docking_input_is_rejected(self):
        blocks, sections = self.minimal_document()
        bad = "최종 2,507개 모화합물을 GNINA docking 대상으로 사용했다."
        blocks.append(("절 4 문단 3", bad))
        sections[0]["paragraphs"].append(bad)
        errors = self.audit(blocks, sections)
        self.assertTrue(any("2,509개와 유효 Pareto 입력 2,507개" in error for error in errors), errors)

    def test_assay_causal_attribution_is_rejected_once(self):
        blocks, sections = self.minimal_document()
        bad = (
            "Assay component 5-fold에서 RMSE가 상승했다. "
            "이 차이는 assay 간 공유 분자를 통한 정보 전달이 차단된 결과이며, "
            "정보 누출을 입증한다."
        )
        blocks.append(("절 3 문단 2", bad))
        sections[0]["paragraphs"].append(bad)
        errors = self.audit(blocks, sections)
        matched = [e for e in errors if "일반화 성능 민감도" in e]
        self.assertEqual(len(matched), 1, errors)

    def test_assay_scope_statement_is_accepted(self):
        blocks, sections = self.minimal_document()
        good = (
            "Assay component 5-fold에서 RMSE가 상승했다. "
            "이 비교의 평가 범위는 분할 전략 변경에 따른 일반화 성능 민감도다."
        )
        blocks.append(("절 3 문단 2", good))
        sections[0]["paragraphs"].append(good)
        errors = self.audit(blocks, sections)
        self.assertFalse(any("일반화 성능 민감도" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
