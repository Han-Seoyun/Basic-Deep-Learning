"""Tests for bounded recovery of incomplete Solar report JSON."""
import json
import importlib.util
from pathlib import Path
import unittest

import partial_output


class PartialOutputTests(unittest.TestCase):
    def test_accepts_complete_report_and_limits_schema(self):
        source = {"title": "제목", "overview": "개요", "sections": [{
            "heading": "결과", "paragraphs": ["첫 문단"],
            "tables": [{"caption": "표 1. 결과", "columns": ["모델", "값"],
                        "rows": [["A", 1]], "after_paragraph": 1}],
            "figures": [{"path": "experiment/a.png", "caption": "그림 1. 결과",
                         "interpretation": "해석", "after_paragraph": 1}],
            "instructions": "노출 금지"}], "reasoning_content": "노출 금지"}
        recovered = partial_output.extract(json.dumps(source, ensure_ascii=False))
        self.assertEqual(recovered["sections"][0]["paragraphs"], ["첫 문단"])
        self.assertNotIn("reasoning_content", recovered)
        self.assertNotIn("instructions", recovered["sections"][0])

    def test_keeps_final_truncated_plain_paragraph(self):
        content = ('{"title":"제목","overview":"개요","sections":['
                   '{"heading":"결과","paragraphs":["완결 문단",'
                   '"마지막 일반 문단은 여기까지 보존')
        recovered = partial_output.extract(content)
        self.assertEqual(recovered["sections"][0]["paragraphs"],
                         ["완결 문단", "마지막 일반 문단은 여기까지 보존"])

    def test_keeps_complete_visuals_and_drops_incomplete_visual(self):
        content = ('{"title":"제목","overview":"개요","sections":[{'
                   '"heading":"결과","paragraphs":["본문"],'
                   '"tables":[{"caption":"표 1. 결과","columns":["값"],'
                   '"rows":[[1]],"after_paragraph":1}],'
                   '"figures":[{"path":"experiment/a.png","caption":"그림 1. 결과",'
                   '"interpretation":"완결 해석","after_paragraph":1},'
                   '{"path":"experiment/b.png","caption":"깨진 그림')
        recovered = partial_output.extract(content)
        section = recovered["sections"][0]
        self.assertEqual(len(section["tables"]), 1)
        self.assertEqual([figure["path"] for figure in section["figures"]],
                         ["experiment/a.png"])

    def test_rejects_patch_reasoning_and_incomplete_metadata(self):
        samples = [
            '',
            'We need revise the report and inspect every error.',
            'Reasoning draft: {"title":"제목","overview":"개요",'
            '"sections":[{"heading":"결과","paragraphs":["본문"]}]}',
            '{"edits":[{"path":"sections[0]","value":"교정"}]}',
            '{"title":"잘린 제목',
            '{"title":"제목","overview":"',
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertIsNone(partial_output.extract(sample))

    def test_cut_overview_is_still_solar_prose(self):
        self.assertEqual(partial_output.extract('{"title":"제목","overview":"잘린 개요')['overview'], '잘린 개요')

    def test_decodes_escapes_without_exposing_json_syntax(self):
        content = ('```json\n{"title":"제목","overview":"개요",'
                   '"sections":[{"heading":"결과","paragraphs":'
                   '["줄 1\\n줄 2와 \\u0041"]}]}')
        recovered = partial_output.extract(content)
        self.assertEqual(recovered["sections"][0]["paragraphs"], ["줄 1\n줄 2와 A"])

    def test_importlib_loading_and_metadata_only_recovery(self):
        path = Path(partial_output.__file__)
        spec = importlib.util.spec_from_file_location("unregistered_partial_output", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.extract('{"title":"제목","overview":"개요","sections":['),
                         {"title": "제목", "overview": "개요", "sections": []})


if __name__ == "__main__":
    unittest.main()
