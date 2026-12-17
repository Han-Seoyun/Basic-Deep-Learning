"""Regression tests for matched-generation metric attribution."""
import unittest

import test_science_guard as fixture


class GenerationMetricGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ScienceGuardTests.setUpClass()
        cls.helper = fixture.ScienceGuardTests()
        cls.helper.contract = fixture.ScienceGuardTests.contract

    def document(self, replacement=None, include_figure=True):
        blocks, sections = self.helper.minimal_document()
        original = sections[0]["paragraphs"][5]
        replacement = replacement if replacement is not None else "생성 방식의 다양성과 모화합물 유사도를 비교했다."
        sections[0]["paragraphs"][5] = replacement
        blocks = [(location, replacement if text == original else text) for location, text in blocks]
        if include_figure:
            sections[0]["figures"].append({
                "path": "experiment/validation_figures/matched_sampling.png",
                "caption": "동일 예산 prior와 Mol2Mol 비교",
                "interpretation": "Mol2Mol은 유사도를 높이고 IntDiv를 낮췄다.",
            })
        return blocks, sections

    def errors(self, replacement=None, include_figure=True):
        blocks, sections = self.document(replacement, include_figure)
        errors = []
        fixture.guard.check(
            blocks, sections,
            {"science_contract": fixture.ScienceGuardTests.contract}, errors,
        )
        return errors

    def test_registered_pinned_figure_satisfies_four_metric_values(self):
        errors = self.errors()
        self.assertFalse([error for error in errors if "IntDiv" in error or "parent_similarity" in error])

    def test_missing_figure_still_requires_all_four_values(self):
        errors = self.errors(include_figure=False)
        generation = [error for error in errors if "IntDiv" in error or "parent_similarity" in error]
        self.assertEqual(len(generation), 4)

    def test_wrong_explicit_prose_is_rejected_even_with_correct_figure(self):
        errors = self.errors(
            "prior IntDiv 0.327과 모화합물 유사도 0.127, "
            "Mol2Mol IntDiv 0.885와 모화합물 유사도 0.805를 비교했다."
        )
        self.assertTrue(any("prior IntDiv 수치 불일치" in error for error in errors))
        self.assertTrue(any("Mol2Mol IntDiv 수치 불일치" in error for error in errors))

    def test_mixed_evidence_and_reverse_method_order(self):
        for text in ("Mol2Mol과 prior의 IntDiv는 각각 0.327과 0.885다.",
                     "prior의 IntDiv와 parent_similarity 중 parent_similarity는 0.127이다."):
            self.assertFalse([err for err in self.errors(text) if "수치 불일치" in err])
        self.assertTrue(any("수치 불일치" in err for err in self.errors("prior parent_similarity 0.805")))

    def test_report_08_metric_first_compact_sentence(self):
        text = ("동일 예산 512회씩 3 seed의 평균 IntDiv는 prior 0.885, "
                "Mol2Mol 0.327이고 모화합물 유사도는 0.127과 0.805다 [16].")
        self.assertFalse([error for error in self.errors(text) if "수치 불일치" in error])

        wrong = text.replace("0.127과 0.805", "0.805와 0.127")
        errors = self.errors(wrong)
        self.assertTrue(any("prior parent_similarity 수치 불일치" in error for error in errors))
        self.assertTrue(any("Mol2Mol parent_similarity 수치 불일치" in error for error in errors))

    def test_compact_respective_values_preserve_model_attribution(self):
        correct = self.errors("prior와 Mol2Mol의 IntDiv는 각각 0.885와 0.327이다.")
        self.assertFalse(any("IntDiv 수치 불일치" in error for error in correct))
        wrong = self.errors("prior와 Mol2Mol의 IntDiv는 각각 0.327과 0.885이다.")
        self.assertTrue(any("prior IntDiv 수치 불일치" in error for error in wrong))
        self.assertTrue(any("Mol2Mol IntDiv 수치 불일치" in error for error in wrong))


if __name__ == "__main__":
    unittest.main()
