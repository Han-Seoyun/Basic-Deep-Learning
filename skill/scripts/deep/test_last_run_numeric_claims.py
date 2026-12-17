"""Regressions from the clean-clone Solar Mini 4.5 report run."""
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
guard = load("science_guard")
source = load("source_facts")
COURSE = json.loads((ROOT / "experiment/source_review/course_evidence.json").read_bytes())


class LastRunNumericClaims(unittest.TestCase):
    def test_cnnscore_compound_claim_and_negated_membership(self):
        blocks = [("절 3 문단 2",
            "CHEMBL4931814보다 CNNscore가 높은 모화합물은 GNINA-retained parent "
            "2,507개 중 58개, six-objective Pareto 433개 중 8개다. "
            "CNNscore가 더 높은 비교 물질 5개는 모두 최근접 학습 Tanimoto <0.40이지만, "
            "이들이 모두 Pareto set에 들었다고 단정하지 않는다.")]
        errors, warnings = [], []
        checks.check_course_claims(blocks, {"course": COURSE}, errors, warnings)
        self.assertEqual((errors, warnings), ([], []))

        wrong = [(blocks[0][0], blocks[0][1].replace("433개 중 8개", "433개 중 58개"))]
        errors, warnings = [], []
        checks.check_course_claims(wrong, {"course": COURSE}, errors, warnings)
        self.assertTrue(any("기준 8" in error for error in errors), errors)

    def test_negated_assay_leakage_is_allowed_but_overclaim_is_rejected(self):
        contract = guard.contract(
            json.loads((ROOT / "experiment/validation_figures/evidence.json").read_bytes()),
            source.build_facts(ROOT))
        valid = ("assay 분할 비교는 분할 변경에 따른 일반화 성능 민감도로 해석하며, "
                 "assay 성능 하락이 누출을 입증하지는 않는다.")
        blocks, sections = self._minimal(contract, valid)
        errors = []
        guard.check(blocks, sections, {"science_contract": contract}, errors)
        self.assertFalse(any("assay 분할 비교" in error for error in errors), errors)

        invalid = "assay 성능 하락은 정보 누출을 입증한다. 다른 조건에서는 확인하지 않았다."
        blocks, sections = self._minimal(contract, invalid)
        errors = []
        guard.check(blocks, sections, {"science_contract": contract}, errors)
        self.assertTrue(any("assay 분할 비교" in error for error in errors), errors)

    def test_table_reference_is_not_an_order_equivalence_claim(self):
        contract = guard.contract(
            json.loads((ROOT / "experiment/validation_figures/evidence.json").read_bytes()),
            source.build_facts(ROOT))
        valid = ("활성 목적과 선별 순서의 민감도는 표 7과 같다. 선별 순서 결과는 그림 3과 같다. "
                 "최초 선별의 통과 수는 순서에 따라 1개에서 15–16개로 달라진다.")
        blocks, sections = self._minimal(contract, valid)
        errors = []
        guard.check(blocks, sections, {"science_contract": contract}, errors)
        self.assertFalse(any("선별 순서 효과" in error for error in errors), errors)

        invalid = "선별 순서에 따른 후보 수 결과는 같다."
        blocks, sections = self._minimal(contract, invalid)
        errors = []
        guard.check(blocks, sections, {"science_contract": contract}, errors)
        self.assertTrue(any("선별 순서 효과" in error for error in errors), errors)

    @staticmethod
    def _minimal(contract, extra):
        candidate = contract["candidate"]
        paragraphs = [
            "pIC50 = -log10(IC50 [M])이며 9-log10(IC50 [nM])와 같다.",
            "활성 gate 2,596개 중 3D 준비를 마친 2,509개 모화합물을 GNINA docking에 "
            "사용했고, 유효 모화합물 2,507개를 Pareto 입력으로 사용했다.",
            f"{candidate['id']}의 canonical isomeric SMILES는 "
            f"{candidate['canonical_isomeric_SMILES']}이다. fluorophenoxy group, "
            "입체중심 1개, 고리 질소 3개를 가진다.",
            "Scaffold 5-fold RMSE는 AttentiveFP 0.973, ExtraTrees 0.940이고 assay "
            "component 5-fold RMSE는 AttentiveFP 1.237, ExtraTrees 1.083이다.",
            "고정 패널에서 CNNscore AUROC 0.5925, CNNaffinity AUROC 0.8175, 활성 순위 "
            "평균 AUROC 0.9550, 순위와 docking AUROC 0.9275로 docking 추가 후 낮아졌다. "
            "PoseBusters는 42개 중 37개가 통과했다.",
            "prior IntDiv 0.885와 모화합물 유사도 0.127, Mol2Mol IntDiv 0.327과 "
            "모화합물 유사도 0.805를 비교했다.",
            extra,
        ]
        tables = [dict(table, caption="검증") for table in
                  json.loads(json.dumps(contract["required_tables"]))]
        sections = [
            {"heading":"결과", "paragraphs":paragraphs, "figures":[], "tables":tables},
            {"heading":"결론", "paragraphs":[
                "CHEMBL4931814를 433개 Pareto set에서 유사도 기준 후 1개 우선 후보로 "
                "선정했다. 목적 변경은 후보를 달라지게 하고 유사도 선적용 순서는 15개와 "
                "16개로 후보 수에 영향을 줬다. 262개 유사체에서 공동 통과 81개, Pareto "
                "65개, 최종 7개를 얻었다."], "figures":[], "tables":[]},
            {"heading":"참고문헌", "paragraphs":[], "figures":[], "tables":[]},
        ]
        blocks = [("문단", text) for section in sections[:-1]
                  for text in section["paragraphs"]]
        for table in tables:
            blocks.extend(("표", " | ".join(map(str, row)))
                          for row in [table["columns"], *table["rows"]])
        return blocks, sections


if __name__ == "__main__":
    unittest.main()
