"""Offline constraint tests. No authoring endpoint or renderer is used."""
import copy
import importlib.util
from pathlib import Path
import unittest


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qa = load("submission_checks")
ROOT = Path(__file__).resolve().parents[3]


class CheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.facts = load("source_facts").build_facts(ROOT)
        cls.sources = {"A": "https://example.org/a", "B": "https://example.org/b"}

    def setUp(self):
        tables = [{"caption": f"표 {i}. 검사", "columns": cols, "rows": rows}
                  for i, (_, cols, rows) in enumerate(qa.evidence_tables(self.facts), 1)]
        self.data = {"title": "검사", "overview": "검사 개요", "sections": [
            {"heading": "검사", "paragraphs": ["검사 [1, 2].", self.facts["final_candidate"]["canonical_isomeric_SMILES"]],
             "tables": tables, "figures": [{"caption": "그림 1. 분석", "interpretation": "검사 결과"}]},
            {"heading": "결론", "paragraphs": ["433개 중 0.40 이상 1개 CHEMBL4931814, 후속 7개."]},
            {"heading": "참고문헌", "paragraphs": ["[1] A. https://example.org/a", "[2] B. https://example.org/b"]}]}

    def check_result(self, text=""):
        before = copy.deepcopy(self.data)
        result = qa.diagnostic_audit(self.data, self.facts, self.sources)  # optional full diagnostics only
        self.assertEqual(self.data, before)
        if text:
            self.assertFalse(result["passed"])
            self.assertIn(text, str(result["errors"]))
        else:
            self.assertTrue(result["passed"], result)
        return result

    def test_accepts_correct_content_and_rounding(self):
        self.data["sections"][0]["paragraphs"] += [
            "ExtraTrees는 AttentiveFP보다 시험 RMSE가 낮고 R²가 높다.",
            "CHEMBL4931814의 CNNscore는 0.921, logS는 −1.453이다.",
            "표준 docking 259개와 보충 docking 2개를 합쳐 261개다.",
            "실측 자료가 없어 미측정으로 구분했다. 차이는 통계적으로 유의하지 않았다."]
        self.data["sections"][0]["tables"][0]["rows"][0][1] = "2,921,148"
        self.check_result()

    def test_single_style_warning(self):
        self.data["sections"][0]["figures"][0]["interpretation"] = "효능을 입증하지 않는다."
        self.assertIn("한계형", str(self.check_result()["warnings"]))

    def test_each_prior_contradiction(self):
        for phrase, label in [
            ("AttentiveFP 6.2, ExtraTrees 5.8이면 두 모델 모두 6 이상이므로 통과한다.", "가상 활성값"),
            ("퓨로[2,3-d]피리미딘 유사 고리", "고리명"),
            ("여섯 목적 Pareto set에서 유일한 후보이다.", "유사도 적용"),
            ("REINVENT 생성 구조 2,000행에 대해 추론했다.", "생성 요청"),
            ("표준 docking 259개에 104종 scaffold가 있다.", "표준·보충"),
            ("ExtraTrees의 RMSE는 0.973, R²는 0.316으로 AttentiveFP보다 낮았다.", "RMSE는 낮고"),
            ("후속 평가는 analogue_evaluation/summary.json을 우선한다.", "내부 파일"),
            ("작성 지침과 프롬프트를 본문에 기재한다.", "내부 파일"),
            ("23,329개를 탈락시켰다.", "탈락 수"),
            ("CHEMBL4931814의 CNNaffinity는 7.650이다.", "CNNaffinity"),
            ("AttentiveFP의 RMSE는 0.973이다.", "RMSE 값")]:
            with self.subTest(phrase=phrase):
                self.data["sections"][0]["figures"][0]["interpretation"] = phrase
                self.check_result(label)

    def test_similarity_cutoff_does_not_mask_candidate_score(self):
        for value, wrong in [("0.4054", False), ("0.4321", True)]:
            errors = []
            qa.check_quantities([("결과", f"Tanimoto 0.40 기준을 적용한 CHEMBL4931814의 학습 Tanimoto는 {value}다.")],
                                self.facts, errors)
            self.assertEqual(bool(errors), wrong)

    def test_parent_similarity_and_priority_words_have_different_scopes(self):
        errors = []
        qa.check_quantities([("결과", "CHEMBL4931814를 입력으로 한 부모 중앙 Tanimoto 0.660714이다.")],
                            self.facts, errors)
        qa._reject_misattributed_counts(
            "유사도를 먼저 적용하면 AttentiveFP 15개가 남는다. "
            "반대로 Pareto 후 유사도는 433개에서 1개로 줄며, 우선 후보가 AttentiveFP에 따라 바뀐다.",
            errors)
        self.assertEqual(errors, [])
        qa.check_quantities([("결과", "CHEMBL4931814의 최근접 학습 Tanimoto 0.660714이다.")],
                            self.facts, errors)
        self.assertIn("nearest_train_Tanimoto", str(errors))
        errors.clear()
        qa._reject_misattributed_counts("유사도를 먼저 적용하면 AttentiveFP 1개가 남는다.", errors)
        self.assertIn("15개", str(errors))

    def test_actual_request_shares_verified_rows(self):
        report = load("report")
        request = report.build_request({"instructions": "test", "evidence": "[]",
                                        "facts": self.facts, "citations": self.sources})
        self.assertEqual((request["model"], request["reasoning_effort"]), ("solar-mini-4-5-261203", "max"))
        end = request["messages"][-1]["content"].split("End of evidence.")[-1]
        for phrase in ("표준 docking", "검산 자료", "https://example.org/a", "CHEMBL4931814",
                       "짧은 평서문", "20쪽", "11pt", "0.40", "104", "표 1."):
            self.assertIn(phrase, end)
        self.assertIn(qa.json.dumps(qa.evidence_tables(self.facts), ensure_ascii=False), end)

    def test_changed_counts_in_each_required_row(self):
        for table in self.data["sections"][0]["tables"]:
            for row in table["rows"]:
                with self.subTest(row=row):
                    value_index = next(i for i, value in enumerate(row[1:], 1)
                                       if isinstance(value, (int, float)))
                    row[value_index] += 1
                    self.check_result("행 불일치")
                    row[value_index] -= 1

    def test_initial_table_exposes_criteria_without_changing_count_audit(self):
        topic, columns, rows = qa.evidence_tables(self.facts)[0]
        self.assertEqual((topic, columns), ("최초 선별", ["단계", "건수", "기준"]))
        criteria = {row[0]: row[2] for row in rows}
        self.assertIn("MW 150–550", criteria["확대 필터 통과 ChEMBL"])
        self.assertIn("AttentiveFP·ExtraTrees pIC50 ≥ 6", criteria["두 모델 활성 기준 통과"])
        self.assertEqual(criteria["Tanimoto ≥ 0.40 적용 후"], "학습 최근접 Tanimoto ≥ 0.40")

    def test_complete_reference_order_is_advisory(self):
        self.data["sections"][0]["paragraphs"][0] = "[2, 1]"
        self.assertIn("첫 등장",str(self.check_result()["warnings"]))

    def test_unregistered_and_orphan_citations(self):
        self.data["sections"][-1]["paragraphs"][0] = "[1] A. https://example.org/c"
        self.check_result("미등록")
        self.setUp()
        self.data["sections"][0]["paragraphs"][0] = "[3]"
        self.check_result("범위를 벗어남")
        self.setUp()
        self.data["sections"][0]["paragraphs"][0] = "[2]"
        self.assertIn("사용하지 않은 참고문헌", str(self.check_result()["warnings"]))
        self.data["sections"][0]["paragraphs"][0] = "[2, 1]"
        self.assertIn("첫 등장", str(self.check_result()["warnings"]))

    def test_table_metrics_and_missing_identity(self):
        self.data["sections"][0]["tables"].append(
            {"caption": "표 3. 시험", "columns": ["모델", "RMSE", "R²"], "rows": [["ExtraTrees", "0.973", "0.205"]]})
        self.check_result("시험 R²")
        self.data["sections"][0]["paragraphs"].pop()
        self.check_result("SMILES")

    def test_repeated_introductions_are_review_flags(self):
        self.data["sections"][0]["figures"] = [
            {"caption": f"그림 {i}. 분석", "interpretation": f"이 그림은 검사 {i} 결과다."} for i in (1, 2)]
        self.assertTrue(self.check_result()["warnings"])


if __name__ == "__main__":
    unittest.main()
