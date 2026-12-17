"""Citation regression tests. No network or authoring endpoint is used."""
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


guard = load("citation_guard", HERE / "citation_guard.py")
sys.path.insert(0, str(ROOT / "skill/scripts"))
prepare = load("prepare_analysis_for_citations", ROOT / "skill/scripts/prepare_analysis.py")


class CitationGuardTests(unittest.TestCase):
    def setUp(self):
        self.citations = prepare.CITATIONS
        self.used = [
            "ChEMBL 37 release — 2,921,148 distinct compounds",
            "ChEMBL pChEMBL and pIC50 molar definition",
            "Sykes et al. (2016), DHODH inhibition overcomes differentiation blockade in AML",
            "RCSB PDB 6J3B",
            "GNINA (McNutt et al.)",
            "PoseBusters physical plausibility checks (Buttenschoen et al., 2024)",
            "DataSAIL",
            "MOSES molecular generation benchmark and IntDiv metric",
            "Chemprop D-MPNN (Heid et al., 2024)",
        ]
        self.refs = [f"[{i}] {key} {self.citations[key]}" for i, key in enumerate(self.used, 1)]
        self.blocks = [
            ("문단 1", "ChEMBL 37에는 2,921,148개 distinct compound가 있다 [1]."),
            ("문단 2", "pIC50은 IC50의 molar 변환으로 정의했다 [2]."),
            ("문단 3", "AML의 DHODH 분화 연구를 근거로 표적을 선택했다 [3]."),
            ("문단 4", "6J3B는 인간 DHODH 구조다 [4]."),
            ("문단 5", "GNINA의 CNN score로 docking pose를 평가했다 [5]."),
            ("문단 6", "PoseBusters로 pose의 기하 타당성을 진단했다 [6]."),
            ("문단 7", "DataSAIL은 저장 split의 유사도 진단에 사용했다 [7]."),
            ("문단 8", "MOSES IntDiv로 생성 다양성을 집계했다 [8]."),
            ("문단 9", "Chemprop D-MPNN을 비교 모델로 실행했다 [9]."),
        ]
        self.sections = [{"paragraphs": []}, {"paragraphs": self.refs}]

    def check(self):
        errors = []
        guard.check(self.blocks, self.sections, self.citations, errors)
        return errors

    def test_accepts_primary_source_bound_to_claim(self):
        self.assertEqual(self.check(), [])
        prompt = guard.instructions(self.citations)
        self.assertIn("primary_source", prompt)
        self.assertIn(self.citations["ChEMBL 37 release — 2,921,148 distinct compounds"], prompt)

    def test_rejects_missing_and_wrongly_bound_primary_source(self):
        self.refs.pop(4)
        self.sections[-1]["paragraphs"] = self.refs
        errors = self.check()
        self.assertTrue(any("GNINA" in error for error in errors), errors)

        self.setUp()
        self.blocks[4] = ("문단 5", "GNINA의 CNN score로 docking pose를 평가했다.")
        errors = self.check()
        self.assertTrue(any("인용 누락" in error and "GNINA" in error for error in errors), errors)

    def test_rejects_vague_reference_label(self):
        self.refs[5] = f"[6] docking software {self.citations[self.used[5]]}"
        self.sections[-1]["paragraphs"] = self.refs
        self.assertTrue(any("자료명" in error for error in self.check()))

    def test_rejects_claim_scope_inflation(self):
        samples = [
            "PoseBusters로 결합 친화도를 검증했다 [5].",
            "GNINA로 생화학적 활성을 확정했다 [4].",
            "DataSAIL로 5-fold 학습 분할을 수행했다 [6].",
            "PDB 6J3B가 1,649개 구조와 462 scaffold를 입증한다 [3].",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.blocks.append(("검사", sample))
                self.assertTrue(any("검사 —" in error for error in self.check()))
                self.blocks.pop()

    def test_paper_and_implementation_are_separate_registered_sources(self):
        pairs = [
            ("Chemprop D-MPNN (Heid et al., 2024)", "Chemprop implementation"),
            ("DataSAIL", "DataSAIL implementation"),
            ("PoseBusters physical plausibility checks (Buttenschoen et al., 2024)", "PoseBusters implementation"),
            ("MOSES molecular generation benchmark and IntDiv metric", "MOSES implementation"),
            ("ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)", "ProLIF implementation"),
        ]
        for paper, implementation in pairs:
            with self.subTest(paper=paper):
                self.assertIn("doi.org", self.citations[paper])
                self.assertIn("github.com", self.citations[implementation])
                self.assertNotEqual(self.citations[paper], self.citations[implementation])


if __name__ == "__main__":
    unittest.main()
