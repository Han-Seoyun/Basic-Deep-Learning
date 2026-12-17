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
    def test_widths_preserve_ids_numbers_and_total(self):
        columns = ["Compound_identifier", "AttentiveFP_pIC50", "설명"]
        rows = [["CHEMBL4931814", "6.5411", "짧은 해석"], ["CHEMBL5952135", "6.4919", "매우 긴 설명 " * 8]]
        widths = layout.column_widths(columns, rows)
        self.assertAlmostEqual(sum(widths), 171.0)
        self.assertGreaterEqual(widths[0], 22.0)
        self.assertGreaterEqual(widths[1], 15.0)

    def test_direction_is_bounded(self):
        cells = layout.emphasis_cells(["ID", "RMSE", "n"], [["A", "1.2", "10"], ["B", "0.9", "20"]])
        self.assertEqual(cells, {(2, 1)})

    def test_large_tables_can_split_between_rows(self):
        self.assertTrue(layout.keep_row_with_next(0, 10))
        self.assertFalse(layout.keep_row_with_next(2, 10))
        self.assertTrue(layout.keep_row_with_next(8, 10))
        self.assertTrue(layout.keep_row_with_next(9, 10))

    def test_compose_fixture_keeps_typography_captions_and_emphasis(self):
        report_spec = importlib.util.spec_from_file_location("layout_report", HERE / "report.py")
        report = importlib.util.module_from_spec(report_spec); report_spec.loader.exec_module(report)
        rows = [["CHEMBL4931814", "1.20", "10"], ["CHEMBL5952135", "0.90", "20"],
                ["CHEMBL1234567", "1.10", "15"], ["CHEMBL7654321", "1.30", "8"],
                ["CHEMBL1111111", "1.05", "12"]]
        data = {"title": "조판 시험", "overview": "표와 참고문헌 조판을 검사한다.", "sections": [
            {"heading": "결과", "paragraphs": ["모델 결과다."], "figures": [], "tables": [{
                "caption": "표 1. 방향이 정의된 성능 비교", "columns": ["Compound_identifier", "RMSE", "n"],
                "rows": rows, "after_paragraph": 1}]},
            {"heading": "참고문헌", "paragraphs": ["[1] Source. https://example.org/long/reference/path"],
             "figures": [], "tables": []}]}
        with tempfile.TemporaryDirectory() as folder:
            from PIL import Image
            png = Path(folder)/"fixture.png"
            Image.new("RGB",(20,20),"white").save(png)
            data["sections"][0]["figures"]=[dict(path=png.name,caption="그림 1. 시험",interpretation="검사 자료",after_paragraph=1)]
            doc = report.compose(Path(folder), {"figures": [png.name]}, data, {png.name:report.digest(png)}, Path(folder))
            self.assertEqual(len(doc.inline_shapes),1)
        table = doc.tables[0]
        self.assertEqual(doc.styles["Normal"].font.size.pt, 11)
        self.assertEqual(doc.styles["Caption"].font.size.pt, 10)
        self.assertEqual(table.cell(2, 1).paragraphs[0].runs[0].font.color.rgb.__str__(), "C62828")
        self.assertIsNone(table.cell(2, 2).paragraphs[0].runs[0].font.color.rgb)
        self.assertIsNotNone(table.rows[0]._tr.get_or_add_trPr().find(qn("w:tblHeader")))
        self.assertTrue(table.rows[2].cells[0].paragraphs[0].paragraph_format.keep_with_next)
        caption = next(p for p in doc.paragraphs if p.style.name == "Caption")
        self.assertEqual(caption.alignment, 1)
        self.assertEqual(table.cell(1, 0).text,"CHEMBL4931814")
        reference = next(p for p in doc.paragraphs if p.text.startswith("[1]"))
        self.assertTrue(reference.text.endswith("https://example.org/long/reference/path"))


if __name__ == "__main__":
    unittest.main()
