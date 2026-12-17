"""Figure-caption citation regressions. No network or report generation."""
import importlib.util
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load("citation_guard_figure", HERE / "citation_guard.py")
sys.path.insert(0, str(ROOT / "skill/scripts"))
prepare = load("prepare_analysis_for_figure_citations", ROOT / "skill/scripts/prepare_analysis.py")


class FigureCaptionCitationTests(unittest.TestCase):
    def setUp(self):
        self.citations = prepare.CITATIONS
        reinvent = "REINVENT4"
        moses = "MOSES molecular generation benchmark and IntDiv metric"
        self.references = [
            f"[1] {reinvent}. {self.citations[reinvent]}",
            f"[2] {moses}. {self.citations[moses]}",
        ]
        self.sections = [{"paragraphs": []}, {"paragraphs": self.references}]

    def check(self, caption):
        errors = []
        guard.check([("절 5 그림 1", caption)], self.sections, self.citations, errors)
        return errors

    def test_requires_primary_source_on_intdiv_figure_claim(self):
        errors = self.check("prior와 Mol2Mol의 IntDiv 및 모화합물 유사도 비교 [1].")
        self.assertTrue(any("source 인용" in error and "MOSES" in error for error in errors), errors)

    def test_accepts_primary_source_on_intdiv_figure_claim(self):
        self.assertEqual(
            self.check("prior와 Mol2Mol의 IntDiv 및 모화합물 유사도 비교 [1, 2]."), [])


if __name__ == "__main__":
    unittest.main()
