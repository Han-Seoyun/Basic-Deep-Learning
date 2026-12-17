"""Regression tests for the data-driven report science guard."""
from pathlib import Path
import importlib.util
import json
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load("science_guard")
source = load("source_facts")


class ScienceGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.extra = json.loads((ROOT / "experiment/validation_figures/evidence.json").read_bytes())
        cls.facts = source.build_facts(ROOT)
        cls.contract = guard.contract(cls.extra, cls.facts)

    def test_contract_is_derived_from_frozen_evidence(self):
        c = self.contract
        self.assertEqual(c["denominators"]["gnina_parents"], 2509)
        self.assertEqual(c["denominators"]["pareto_parents"], 2507)
        self.assertEqual(c["candidate"]["predictions"]["hERG"], "0.280")
        self.assertEqual(c["selection_order"][0]["pareto_then_similarity"], [433, 1])
        self.assertEqual(c["selection_order"][0]["similarity_then_pareto"], [20, 15])
        self.assertEqual(c["docking_control"]["AUROC"]["rank_mean_activity"], "0.9550")
        self.assertEqual(c["generation_comparison"]["prior"]["IntDiv"], "0.885")

    def minimal_document(self):
        c = self.contract
        candidate = c["candidate"]
        paragraphs = [
            "pIC50 = -log10(IC50 [M])이며 9-log10(IC50 [nM])와 같다.",
            "활성 gate는 2,596개였고 3D 준비를 마친 2,509개 모화합물, 3,879개 state를 GNINA docking에 사용했다. 유효 모화합물 2,507개를 Pareto 입력으로 사용했다.",
            f"{candidate['id']}의 canonical isomeric SMILES는 {candidate['canonical_isomeric_SMILES']}이다. fluorophenoxy group, 입체중심 1개, 고리 질소 3개를 가진다.",
            "Scaffold 5-fold RMSE는 attentivefp 0.973, extratrees 0.940이고 assay component 5-fold RMSE는 attentivefp 1.237, extratrees 1.083이다.",
            "고정 극단 대조군 40개에서 CNNscore AUROC 0.5925, CNNaffinity AUROC 0.8175, rank mean activity AUROC 0.9550, rank plus docking AUROC 0.9275였고 docking 추가 후 하락했다. PoseBusters는 42개 중 37개가 통과했다.",
            "prior 512회 x 3 seed의 IntDiv 0.885와 모화합물 유사도 0.127, Mol2Mol 512회 x 3 seed의 IntDiv 0.327과 모화합물 유사도 0.805를 비교했다.",
        ]
        tables = [dict(t,caption="검증") for t in json.loads(json.dumps(c["required_tables"]))]
        sections = [{"heading":"결과","paragraphs":paragraphs,"figures":[],"tables":tables}, {"heading": "결론", "paragraphs": [
            "CHEMBL4931814를 433개 Pareto set에서 유사도 기준 후 1개 우선 후보로 선정했다. 목적 변경은 후보를 달라지게 하고 유사도 선적용 순서는 15개와 16개로 후보 수에 영향을 줬다. 262개 유사체에서 공동 통과 81개, Pareto 65개, 최종 7개를 얻었다."
        ], "figures": [], "tables": []}, {"heading": "참고문헌", "paragraphs": [], "figures": [], "tables": []}]
        blocks = [("문단", p) for s in sections[:-1] for p in s["paragraphs"]]
        for s in sections[:-1]:
            for t in s["tables"]:
                blocks.extend(("표", " | ".join(map(str, row))) for row in [t["columns"], *t["rows"]])
        return blocks, sections

    def test_valid_minimal_document_passes(self):
        blocks, sections = self.minimal_document()
        errors = []
        guard.check(blocks, sections, {"science_contract": self.contract}, errors)
        self.assertEqual(errors, [])

    def test_05_failures_are_detected(self):
        blocks, sections = self.minimal_document()
        replacements = {
            "2,509개 모화합물": "2,596개 구조",
            "9-log10(IC50 [nM])": "IC50(nM)의 음의 로그",
            "433개 Pareto set에서 유사도 기준 후 1개": "Pareto를 먼저 계산하고 유사도 기준 후 15개",
            "고리 질소 3개": "산소가 포함된 furo 고리",
            "docking 추가 후 하락했다": "전체 적중률이 개선됐다",
        }
        text = "\n".join(t for _, t in blocks)
        for old, new in replacements.items():
            with self.subTest(old=old):
                mutated = [(loc, t.replace(old, new)) for loc, t in blocks]
                mutated_sections = json.loads(json.dumps(sections, ensure_ascii=False))
                for section in mutated_sections:
                    section["paragraphs"] = [p.replace(old, new) for p in section["paragraphs"]]
                errors = []
                guard.check(mutated, mutated_sections, {"science_contract": self.contract}, errors)
                self.assertTrue(errors, text)

    def test_wrong_candidate_table_value_is_detected(self):
        blocks, sections = self.minimal_document()
        sections[0]["tables"][0]["rows"][0][1] = "6.999"
        errors = []
        guard.check(blocks, sections, {"science_contract": self.contract}, errors)
        self.assertTrue(any("AttentiveFP_pIC50" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
