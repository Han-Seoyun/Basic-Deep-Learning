"""Focused regressions for the science errors found in report 07."""
from pathlib import Path
import importlib.util
import json
import unittest


HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load("science_guard")
base = load("test_science_guard")


class Science07Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.ScienceGuardTests.setUpClass()
        cls.contract = base.ScienceGuardTests.contract

    def document(self):
        fixture = base.ScienceGuardTests(methodName="test_valid_minimal_document_passes")
        return fixture.minimal_document()

    def run_guard(self, blocks, sections):
        errors = []
        guard.check(blocks, sections, {"science_contract": self.contract}, errors)
        return errors

    def append_result(self, blocks, sections, text):
        sections = json.loads(json.dumps(sections, ensure_ascii=False))
        sections[0]["paragraphs"].append(text)
        return [*blocks, ("추가 결과", text)], sections

    def test_contract_contains_values_recalculated_from_raw_joins(self):
        population = self.contract["population_audit"]
        self.assertEqual(population["all_pareto_parents"], 2507)
        self.assertEqual(population["all_22_pass"], 2208)
        self.assertEqual(population["six_objective_parents"], 433)
        self.assertEqual(population["six_objective_all_22_pass"], 362)

        datasail = self.contract["applicability"]["DataSAIL"]
        self.assertEqual(datasail["test_n"], 253)
        self.assertEqual(datasail["mean_test_max_similarity"], "0.723161")
        self.assertEqual(datasail["maximum_test_max_similarity"], "1.000")
        self.assertEqual(datasail["count_ge_0_80"], 70)

        redocking = self.contract["docking_control"]["redocking_attribution"]
        self.assertEqual(redocking["ligand"], "B5O co-crystal ligand")
        self.assertEqual(redocking["seed_RMSD_A"], [
            {"seed": 17, "RMSD_A": "0.916"},
            {"seed": 29, "RMSD_A": "0.601"},
            {"seed": 43, "RMSD_A": "0.881"},
        ])

    def test_four_report_07_science_errors_are_detected(self):
        cases = {
            "seed swap": ("B5O redocking seed 17의 RMSD는 0.601 Å이다.", "seed 17 RMSD 기준"),
            "parent noun": ("Pareto 433개 모화합물 중 PoseBusters 22개 항목 전체를 통과한 구조는 2,208개다.", "부분집합 분모 혼동"),
            "mixed ligand": ("B5O redocking RMSD는 0.916 Å, CHEMBL4931814_s1은 0.601 Å, CHEMBL5952135_s1은 0.881 Å이다.", "B5O seed별 redocking RMSD"),
            "different mean": ("DataSAIL 시험 최대 유사도 0.723161, 무작위 100개 평균 0.790202였다.", "test별 최대 유사도의 평균"),
            "population denominator": (
                "six-objective Pareto 433개 중 PoseBusters 22개 항목을 모두 통과한 물질은 2,208개였다.",
                "부분집합 분모 혼동",
            ),
            "q90 direction": (
                "후보의 q90 하한값은 4.932와 4.921로 모두 pIC50 6을 상회했다.",
                "pIC50 6보다 낮음",
            ),
            "candidate redocking attribution": (
                "CHEMBL4931814의 redocking RMSD는 0.601 Å였다.",
                "B5O seed별 redocking RMSD",
            ),
            "DataSAIL mean/max": (
                "DataSAIL test ECFP4 유사도의 전체 최댓값은 0.723161이었다.",
                "test별 최대 유사도의 평균",
            ),
        }
        for name, (text, marker) in cases.items():
            with self.subTest(name=name):
                blocks, sections = self.document()
                blocks, sections = self.append_result(blocks, sections, text)
                errors = self.run_guard(blocks, sections)
                self.assertTrue(any(marker in error for error in errors), errors)

    def test_correct_attributions_do_not_trigger_new_checks(self):
        blocks, sections = self.document()
        correct = (
            "PoseBusters 22개 항목은 전체 Pareto 입력 2,507개 중 2,208개가 통과했고, "
            "six-objective Pareto 부분집합 433개 중 362개가 통과했다. "
            "후보의 q90 하한 4.932와 4.921은 pIC50 6보다 낮다. "
            "B5O co-crystal ligand의 seed 17, 29, 43 redocking RMSD는 각각 "
            "0.916, 0.601, 0.881 Å이며 후보 물질의 RMSD가 아니다. "
            "DataSAIL의 0.723161은 test 화합물별 최대 ECFP4 유사도의 평균이고 전체 최댓값은 1.0이다."
        )
        blocks, sections = self.append_result(blocks, sections, correct)
        self.assertEqual(self.run_guard(blocks, sections), [])

    def test_gnina_count_is_accepted_by_preparation_stage_semantics(self):
        blocks, sections = self.document()
        old = (
            "활성 gate는 2,596개였고 3D 준비를 마친 2,509개 모화합물, 3,879개 state를 "
            "GNINA docking에 사용했다. 유효 모화합물 2,507개를 Pareto 입력으로 사용했다."
        )
        new = (
            "활성 gate는 2,596개였고 3D 구조 준비를 마친 모화합물은 2,509개였다. "
            "각 이온화 및 입체 상태를 분리한 뒤 파일 무결성과 원자 유형을 점검하고, "
            "수용체 좌표계와 탐색 상자를 고정하였다. 3,879개 state를 GNINA docking에 사용했다. "
            "유효 모화합물 2,507개를 Pareto 입력으로 사용했다."
        )
        blocks = [(loc, text.replace(old, new)) for loc, text in blocks]
        sections = json.loads(json.dumps(sections, ensure_ascii=False))
        sections[0]["paragraphs"] = [text.replace(old, new) for text in sections[0]["paragraphs"]]
        self.assertEqual(self.run_guard(blocks, sections), [])


if __name__ == "__main__":
    unittest.main()
