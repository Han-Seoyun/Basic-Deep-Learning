import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from docx.oxml.ns import qn


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("layout_helpers", HERE / "layout_helpers.py")
layout = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(layout)


class LayoutHelperTests(unittest.TestCase):
    def test_repeated_header_keeps_name_out_of_body_and_footer(self):
        from docx import Document
        doc = Document()
        doc.add_heading("제목", 0)
        doc.add_paragraph("연구 개요")
        section = doc.sections[0]
        fmt = json.loads((HERE.parents[1]/"assets/report-style.json").read_bytes())
        for _ in range(2):
            layout.report_header(section, fmt)
            layout.report_footer(section)
        self.assertFalse(section.different_first_page_header_footer)
        self.assertEqual([p.text for p in doc.paragraphs], ["제목", "연구 개요"])
        header = section.header.paragraphs[0]
        self.assertEqual(header._p.xpath("./w:r/w:t/text()"), [fmt["header_left"], "20251261한서윤"])
        self.assertEqual(header.alignment, 0)
        self.assertEqual(header.runs[0].font.size.pt, 10)
        self.assertEqual(header.runs[-1].font.size.pt, 11)
        self.assertEqual(header._p.xpath("./w:r/w:ptab/@w:alignment"), ["right"])
        self.assertEqual(header._p.xpath("./w:pPr/w:pBdr/w:bottom/@w:val"), ["single"])
        self.assertEqual(header._p.xpath("./w:pPr/w:pBdr/w:bottom/@w:sz"), ["4"])
        layout.report_header(section, fmt, status="부분 원고 · 검증 대기")
        self.assertIn("부분 원고", header.text)
        self.assertTrue(header.text.endswith("20251261한서윤"))
        self.assertEqual(len(header._p.xpath("./w:pPr/w:pBdr")), 1)
        footer = section.footer.paragraphs[0]
        self.assertEqual(footer.text, "")
        self.assertEqual(footer.alignment, 2)
        self.assertEqual(footer._p.xpath("./w:fldSimple/@w:instr"), ["PAGE"])

    def test_widths_preserve_ids_numbers_and_total(self):
        columns = ["Compound_identifier", "AttentiveFP_pIC50", "설명"]
        rows = [["CHEMBL4931814", "6.5411", "짧은 해석"], ["CHEMBL5952135", "6.4919", "매우 긴 설명 " * 8]]
        widths = layout.column_widths(columns, rows)
        self.assertAlmostEqual(sum(widths), 171.0)
        self.assertGreaterEqual(widths[0], 22.0)
        self.assertGreaterEqual(widths[1], 15.0)

    def test_candidate_headers_have_readable_width(self):
        columns = ["ID", "AttentiveFP pIC50", "ExtraTrees pIC50", "CNNscore", "CNNaffinity", "Tanimoto"]
        rows = [["CHEMBL4931814", "6.5411", "6.4947", "0.921", "5.7472", "0.4054"],
                ["CHEMBL5952135", "6.4919", "7.4045", "0.884", "6.4881", "0.4062"]]
        widths = layout.column_widths(columns, rows)
        self.assertAlmostEqual(sum(widths), 171.0)
        self.assertGreaterEqual(widths[4], 20.0)

    def test_new_initial_and_adme_tables_fit_the_text_area(self):
        initial = layout.column_widths(
            ["단계", "건수", "기준"],
            [["ChEMBL 37 고유 화합물 통계", "2921148", "등록 통계"],
             ["두 모델 활성 기준 통과", "2596", "두 예측 pIC50 ≥ 6, 차이 ≤ 1.5"]])
        adme = layout.column_widths(
            ["예측 지표", "CHEMBL4931814", "CHEMBL5952135", "차이"],
            [["PAMPA_NCATS", "0.9835", "0.5372", "+0.4464"],
             ["CYP3A4 억제", "0.0511", "0.0214", "+0.0297"],
             ["CYP2D6 억제", "0.0201", "0.0418", "−0.0217"]])
        self.assertAlmostEqual(sum(initial), 171.0)
        self.assertAlmostEqual(sum(adme), 171.0)
        self.assertGreater(initial[2], initial[1])
        self.assertTrue(all(width >= 18 for width in adme[1:]))

    def test_model_card_can_break_without_stranding_caption_or_header(self):
        headings=["모델·버전","학습 대상","입력","출력·방향"]
        widths=layout.column_widths(headings,[["AttentiveFP · dgllife 0.3.2","DHODH pIC50","SMILES","pIC50↑"]])
        self.assertAlmostEqual(sum(widths),171)
        self.assertGreater(widths[0],35)
        keep=[layout.keep_row_with_next(i,8,7,column_count=4,allow_split=True) for i in range(8)]
        self.assertEqual(keep,[True,True,False,False,False,False,True,True])

    def test_display_count_uses_separators_without_mutating_value(self):
        raw = "2921148"
        self.assertEqual(layout.display_value("건수", raw), "2,921,148")
        self.assertEqual(raw, "2921148")
        self.assertEqual(layout.display_value("pIC50", "6541"), "6541")

    def test_direction_is_bounded(self):
        cells = layout.emphasis_cells(["ID", "RMSE", "n"], [["A", "1.2", "10"], ["B", "0.9", "20"]])
        self.assertEqual(cells, {(2, 1)})

    def test_large_tables_can_split_between_rows(self):
        self.assertTrue(layout.keep_row_with_next(0, 10))
        self.assertFalse(layout.keep_row_with_next(2, 10))
        self.assertTrue(layout.keep_row_with_next(8, 10))
        self.assertTrue(layout.keep_row_with_next(9, 10))

    def test_compact_table_stays_together_when_it_can_fit(self):
        self.assertTrue(all(layout.keep_row_with_next(i, 11, 7, column_count=3)
                            for i in range(11)))
        self.assertFalse(layout.keep_row_with_next(2, 18, 7, column_count=3))

    def test_relevant_exhibit_lead_in_is_recognized(self):
        self.assertTrue(layout.exhibit_lead_in("그림 8은 GNINA 점수 분포를 비교한다."))
        self.assertTrue(layout.exhibit_lead_in("표 7에 후속 유사체 결과를 제시한다."))
        self.assertFalse(layout.exhibit_lead_in("이 결과의 해석은 조건에 따라 달라진다."))

    def test_compose_fixture_keeps_typography_captions_and_emphasis(self):
        report_spec = importlib.util.spec_from_file_location("layout_report", HERE / "report.py")
        report = importlib.util.module_from_spec(report_spec); report_spec.loader.exec_module(report)
        rows = [["CHEMBL4931814", "1.20", "10000"], ["CHEMBL5952135", "0.90", "20"],
                ["CHEMBL1234567", "1.10", "15"], ["CHEMBL7654321", "1.30", "8"],
                ["CHEMBL1111111", "1.05", "12"]]
        data = {"title": "조판 시험", "overview": "표와 참고문헌 조판을 검사한다.", "sections": [
            {"heading": "결과", "paragraphs": ["표 1에 모델 결과를 제시한다.", "그림 1은 모델 결과를 비교한다."], "figures": [], "tables": [{
                "caption": "표 1. 방향이 정의된 성능 비교", "columns": ["Compound_identifier", "RMSE", "n"],
                "rows": rows, "after_paragraph": 1}]},
            {"heading": "참고문헌", "paragraphs": ["[1] Source. https://example.org/long/reference/path"],
             "figures": [], "tables": []}]}
        with tempfile.TemporaryDirectory() as folder:
            from PIL import Image
            png = Path(folder)/"fixture.png"
            Image.new("RGB",(20,20),"white").save(png)
            data["sections"][0]["figures"]=[dict(path=png.name,caption="그림 1. 시험",interpretation="검사 자료",after_paragraph=2)]
            doc = report.compose(Path(folder), {"figures": [png.name]}, data, {png.name:report.digest(png)}, Path(folder))
            header = doc.sections[0].header.paragraphs[0]
            self.assertTrue(header.text.startswith("AML 치료 후보 선별을 위한 인간 DHODH 가상 스크리닝"))
            self.assertTrue(header.text.endswith("20251261한서윤"))
            self.assertFalse(any("20251261한서윤" in p.text for p in doc.paragraphs))
            self.assertEqual(doc.sections[0].footer.paragraphs[0].text, "")
            self.assertEqual(len(doc.inline_shapes),1)
        table = doc.tables[0]
        self.assertEqual(doc.styles["Normal"].font.size.pt, 11)
        self.assertEqual(doc.styles["Caption"].font.size.pt, 10)
        self.assertEqual(table.cell(2, 1).paragraphs[0].runs[0].font.color.rgb.__str__(), "C62828")
        self.assertIsNone(table.cell(2, 2).paragraphs[0].runs[0].font.color.rgb)
        self.assertIsNotNone(table.rows[0]._tr.get_or_add_trPr().find(qn("w:tblHeader")))
        self.assertTrue(table.rows[2].cells[0].paragraphs[0].paragraph_format.keep_with_next)
        self.assertEqual(table.cell(1, 2).text, "10,000")
        self.assertEqual(rows[0][2], "10000")
        self.assertIsNotNone(table.cell(0, 1)._tc.get_or_add_tcPr().find(qn("w:noWrap")))
        caption = next(p for p in doc.paragraphs if p.style.name == "Caption")
        self.assertEqual(caption.alignment, 1)
        self.assertEqual(table.cell(1, 0).text,"CHEMBL4931814")
        for text in ("표 1에 모델 결과를 제시한다.", "그림 1은 모델 결과를 비교한다."):
            self.assertTrue(next(p for p in doc.paragraphs if p.text == text).paragraph_format.keep_with_next)
        picture = next(p for p in doc.paragraphs if p._p.xpath('.//w:drawing'))
        self.assertTrue(picture.paragraph_format.keep_with_next)
        figure_caption = [p for p in doc.paragraphs if p.style.name == "Caption"][1]
        self.assertTrue(figure_caption.paragraph_format.keep_with_next)
        reference = next(p for p in doc.paragraphs if p.text.startswith("[1]"))
        self.assertTrue(reference.text.endswith("https://example.org/long/reference/path"))
        self.assertFalse(reference.paragraph_format.widow_control)
        self.assertEqual(reference.paragraph_format.space_after.pt, 3)


if __name__ == "__main__":
    unittest.main()
