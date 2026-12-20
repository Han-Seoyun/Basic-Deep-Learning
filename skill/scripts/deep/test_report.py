"""Offline invariants; synthetic fixtures are NOT report-generation evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import shutil
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('report', Path(__file__).with_name('report.py'))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class ReportTests(unittest.TestCase):
    def test_editorial_review_preserves_text_and_flags_repetition(self):
        sample = {'sections': [{'heading': '선별', 'paragraphs': [
            'PAINS를 적용했다. 학습 유사도에 따른 전선이다.',
            '입증하지 않았다. 확인되지 않았다.']}]}
        original = copy.deepcopy(sample)
        warnings = r.editorial_review(sample)['warnings']
        for marker in ['PAINS', 'Tanimoto', '한계', '계산 자원', 'ChEMBL', '모호한']:
            self.assertTrue(any(marker in w for w in warnings))
        self.assertEqual(sample, original)

    def test_scope_and_original_terms(self):
        for phrase in ('유용하지만 실측값이 아니다.', '예측일 뿐이다.', '효능을 의미하지 않는다.',
                       '효능을 입증하지 않는다.', '효능을 검증하지 않는다.'):
            data = {'sections': [{'heading': '결과', 'paragraphs': [phrase]}]}
            self.assertIn('한계형', str(r.editorial_review(data)))
        data = {'sections': [{'heading': '결과', 'paragraphs': ['차이는 통계적으로 유의하지 않았다.'],
                              'tables': [{'caption': '성능 비교', 'columns': ['RMSE'], 'rows': [['0.97']]}],
                              'figures': [{'path': 'a.png', 'caption': '그림 1. scaffold holdout 결과'}]}],
                'title': '모델 평가'}
        r.validate_document(data, ['a.png'])
        for marker in ('한계형', '영어 원어', '모호한 용어'):
            self.assertNotIn(marker, str(r.editorial_review(data)))
        data['sections'][0]['figures'][0]['caption'] = '그림 1. 스캐폴드 홀드아웃'
        data['sections'][0]['tables'][0]['rows'][0][0] = '우수한 성능'
        warnings = str(r.editorial_review(data))
        self.assertIn('영어 원어', warnings)
        self.assertIn('모호한 용어', warnings)

    def test_caption_cannot_replace_argument(self):
        data = {'sections': [{'heading': '토의', 'paragraphs': ['작업을 완료했다.'],
                'figures': [{'caption': 'AML 분화 DHODH 6J3B KDM1A'}]}]}
        warnings = ' '.join(r.editorial_review(data)['warnings'])
        for key in ['target_rationale', 'model_selection', 'candidate_structure', 'expanded_search', '작업 보고']:
            self.assertIn(key, warnings)

    def test_four_argument_reviews_required_for_new_runs(self):
        spec = importlib.util.spec_from_file_location('orchestrator', Path(r.__file__).parents[1] / 'orchestrator.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        keys = ['target_rationale', 'model_selection', 'candidate_structure', 'expanded_search']
        h = {'section_budget': {'writing_mode': 'research_article'},
             'required_questions': {k: {'evidence': [k]} for k in keys}}
        qa = {'reviewed_pages': [1], 'argument_checks': {
            k: {'passed': True, 'page': 1, 'detail': 'test', 'evidence': k} for k in keys}}
        module.verify_argument_review(h, qa)
        for field, bad in [('page', 2), ('detail', ''), ('passed', False), ('evidence', 'wrong')]:
            invalid = copy.deepcopy(qa)
            invalid['argument_checks'][keys[0]][field] = bad
            with self.assertRaises(ValueError):
                module.verify_argument_review(h, invalid)
        del qa['argument_checks'][keys[-1]]
        with self.assertRaises(ValueError):
            module.verify_argument_review(h, qa)

    def test_relocated_bundle_uses_shared_and_screening_instructions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(r, 'ROOT', Path(folder).resolve()):
            root = Path(folder)
            r.write(root / 'experiment/manifest.json', {'schema_version': 1, 'artifacts': []})
            bundle = r.bundle()
            self.assertIn('FILE: references/common/guide.md', bundle['instructions'])
            self.assertIn('FILE: references/deep/screening.md', bundle['instructions'])
            self.assertNotIn('FILE: solar-data-mining-report/references/fentanyl-project.md', bundle['instructions'])
            self.assertIn('scripts/deep/report.py', bundle['hashes'])
            self.assertIn('references/common/scientific-writing.md', bundle['hashes'])
            self.assertIn('references/common/visualization.md', bundle['hashes'])
            self.assertIn('complete report must be written in clear academic Korean', bundle['instructions'])
            self.assertIn('docking', bundle['missing_roles'])

    def test_relocated_cli_writes_only_to_selected_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            r.write(root / 'experiment/manifest.json', {'schema_version': 1, 'artifacts': []})
            result = subprocess.run([sys.executable, str(Path(r.__file__).resolve()), 'prepare'],
                                    cwd=root, capture_output=True, text=True, check=True)
            self.assertFalse(json.loads(result.stdout)['ready_for_generation'])
            self.assertTrue((root / 'report/preflight.json').is_file())

    def test_local_key_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(r, 'ROOT', Path(folder)), patch.dict(r.os.environ, {}, clear=True):
            self.assertIsNone(r.load_api_key())
            p = Path(folder) / '.env'
            p.write_text('# ignored\nUPSTAGE_API_KEY="test-dummy-key"\n')
            self.assertEqual(r.load_api_key(), 'test-dummy-key')
            with patch.dict(r.os.environ, {'UPSTAGE_API_KEY': 'test-env-key'}):
                self.assertEqual(r.load_api_key(), 'test-env-key')
            p.write_text('UPSTAGE_API_KEY=\n')
            self.assertIsNone(r.load_api_key())

    def test_missing_evidence_prevents_api_call(self):
        with patch.object(r.urllib.request, 'urlopen') as call:
            with self.assertRaisesRegex(ValueError, 'Missing required evidence'):
                r.generate({'missing_roles': ['docking']})
            call.assert_not_called()

    def test_tampered_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(r, 'ROOT', Path(folder).resolve()):
            root = Path(folder)
            (root / 'experiment').mkdir()
            (root / 'experiment/data.json').write_text('{}')
            r.write(root / 'experiment/manifest.json', {'schema_version': 1, 'artifacts': [
                {'path': 'experiment/data.json', 'role': 'admet_summary', 'sha256': 'wrong'}]})
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                r.bundle()

    def test_unregistered_figure_rejected(self):
        data = {'title': '가상 시험', 'sections': [
            {'heading': '시험'+str(i), 'paragraphs': [], 'figures': []} for i in range(4)]}
        data['sections'][0]['figures'] = [{'path': '../outside.png', 'caption': 'Test'}]
        with self.assertRaisesRegex(ValueError, 'Unregistered figure'):
            r.validate_document(data, [])

    def test_non_korean_report_text_is_rejected(self):
        data = {'title': 'English title', 'sections': [
            {'heading': '결과', 'paragraphs': ['Synthetic evidence.'],
             'figures': [{'path': 'experiment/figures/test.png', 'caption': '그림 1. 시험'}]}]}
        with self.assertRaisesRegex(ValueError, 'Title must be written in Korean'):
            r.validate_document(data, ['experiment/figures/test.png'])

    def test_only_duplicate_closing_token_can_be_recovered(self):
        data = {"sections":[{"heading":"참고문헌","paragraphs":["[1] 문자열 ]] 유지."],"tables":[],"figures":[]}]}
        raw = json.dumps(data, ensure_ascii=False)
        malformed = raw.replace('], "tables"', ']], "tables"')
        self.assertEqual(r.solar_document(malformed), data)
        with self.assertRaises(json.JSONDecodeError):
            r.solar_document(malformed[:-1])
        with self.assertRaises(json.JSONDecodeError):
            r.solar_document(raw.replace('], "tables"', '],, "tables"'))

    def test_request_explicitly_requires_academic_korean(self):
        request = r.build_request({'instructions': 'SYSTEM', 'evidence': '{"test": true}',
                                   'figures': ['1.png', '2.png', '3.png', '4.png']})
        self.assertIn('Korean glosses are optional', request['messages'][0]['content'])
        self.assertNotIn('Define them once in Korean', request['messages'][0]['content'])
        self.assertIn('academic Korean', request['messages'][1]['content'])
        prompt = request['messages'][1]['content']
        for concept in ['research article', 'KDM1A', '6J3B', 'AttentiveFP', 'CHEMBL4931814', 'Mol2Mol', '104종']:
            self.assertIn(concept, prompt)
        for stale in ['900 words', '300 Korean characters', 'Exactly five sections', '1,1,1,1,3']:
            self.assertNotIn(stale, prompt)
        for stale in ('at most 2 compact tables', 'exactly the 4 registered figures', 'Keep all four'):
            self.assertNotIn(stale, str(request['messages']))
        for rule in ('20 pages', '11pt', 'Never pad', '4.png', 'scaffold holdout', '방어적 결말', '미측정'):
            self.assertIn(rule, prompt)
        self.assertTrue(request['messages'][0]['content'].startswith('SYSTEM'))
        self.assertEqual(request['max_tokens'], 65536)
        self.assertEqual(request['reasoning_effort'], 'max')

    def test_adaptive_text_and_figure_limits(self):
        figure = 'experiment/figures/test.png'
        base = {'title': '가상 시험', 'sections': [{
            'heading': '결과', 'paragraphs': ['근거를 확인했다.'],
            'tables': [], 'figures': [{'path': figure, 'caption': '그림 1. 시험'}],
        }]}
        r.validate_document(base, [figure])

        expanded = copy.deepcopy(base)
        expanded['sections'] += [
            {'heading': '연구 방법', 'paragraphs': ['연구 근거 ' * 40] * 3}
            for _ in range(7)]
        r.validate_document(expanded, [figure])

        section = base['sections'][0]
        section['tables'] = [{'caption': '표 비교', 'columns': ['항목'] * 7,
                              'rows': [['값'] * 7 for _ in range(12)]} for _ in range(3)]
        figures = [f'experiment/figures/dhodh/{i}.png' for i in range(6)]
        section['figures'] = [{'path': path, 'caption': '그림 비교', 'interpretation': '결과 해석'}
                              for path in reversed(figures)]
        r.validate_document(base, figures)
        section['figures'] = section['figures'][:2]
        r.validate_document(base, figures)
        section['figures'].append(section['figures'][0])
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            r.validate_document(base, figures)
        section['figures'].pop()
        section['tables'][0]['rows'][0].pop()
        with self.assertRaises(ValueError):
            r.validate_document(base, figures)

    def test_handoff_uses_page_limit_and_rejects_old_caps(self):
        budget = {
            'language': 'Korean', 'max_pages': 20, 'target_pages': 'adaptive',
            'body_font_pt': 11, 'writing_mode': 'research_article',
        }
        r.validate_section_budget({'section_budget': budget})
        stale = copy.deepcopy(budget)
        stale['body_words_max'] = 2500
        with self.assertRaisesRegex(ValueError, 'Research report budget mismatch'):
            r.validate_section_budget({'section_budget': stale})

    def test_offline_document_rendering(self):
        import base64
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            fig = 'experiment/figures/test.png'
            image = run / 'assets' / fig
            image.parent.mkdir(parents=True)
            image.write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a3ioAAAAASUVORK5CYII='))
            data = {'title': '시험 문서', 'overview': '개요 시험', 'sections': [
                {'heading': '시험 ' + str(i), 'paragraphs': ['한글 표시 시험 문장.'],
                 'tables': [], 'figures': []} for i in range(4)]}
            data['sections'][0]['figures'] = [{'path': fig, 'caption': '그림 1. 시험', 'interpretation': '해석 시험'}]
            data['sections'][0]['tables'] = [{'caption': '표 1. 시험', 'columns': ['화합물 ID', 'RMSE'],
                                               'rows': [['LONG_CHEMICAL_IDENTIFIER' if i == 0 else 'TEST',
                                                         f'{1.2-i/100:.2f}'] for i in range(12)]}]
            r.write(run / 'document.json', data)
            r.write(run / 'request.json', {'TEST_ONLY': True})
            r.write(run / 'response.json', {'TEST_ONLY': True, 'model': r.MODEL, 'choices': [{'message': {'content': json.dumps(data)}}]})
            r.write(run / 'bundle.json', {'figures': [fig]})
            provenance = {'TEST_ONLY': True, 'model_requested': r.MODEL, 'model_returned': r.MODEL, 'input_sha256': {fig: r.digest(image)}}
            provenance.update({n + '_sha256': r.digest(run / (n + '.json')) for n in ['document', 'request', 'response']})
            r.write(run / 'provenance.json', provenance)
            (run / 'report').mkdir()
            with patch.object(r, 'ROOT', run):
                r.render(run)
            validation = json.loads((run / 'layout_validation.json').read_text())
            self.assertEqual(validation['format'], 'DOCX')
            self.assertEqual(validation['report_language'], 'Korean')
            self.assertEqual(validation['proofing_language'], 'ko-KR')
            from docx import Document
            doc = Document(run / 'report/DHODH_Virtual_Screening.docx')
            self.assertTrue(all(x.font.size.pt == 11 for p in doc.paragraphs if p.style.name == 'Normal' for x in p.runs))
            table = doc.tables[0]
            self.assertEqual(len(table.rows), 13)
            self.assertTrue(table.rows[0]._tr.xpath('./w:trPr/w:tblHeader'))
            self.assertTrue(table.cell(0, 0).paragraphs[0].paragraph_format.keep_with_next)
            self.assertTrue(table.cell(1, 0).paragraphs[0].paragraph_format.keep_with_next)
            self.assertFalse(table.cell(4, 0).paragraphs[0].paragraph_format.keep_with_next)
            self.assertTrue(table.cell(11, 0).paragraphs[0].paragraph_format.keep_with_next)
            self.assertTrue(table.cell(12, 0).paragraphs[0].paragraph_format.keep_with_next)
            self.assertGreater(table.columns[0].width, table.columns[1].width)
            best = table.cell(12, 1).paragraphs[0].runs[0]
            self.assertTrue(best.bold)
            self.assertEqual(str(best.font.color.rgb), 'C62828')
            section = doc.sections[0]
            for length, mm in zip([section.page_width, section.page_height, section.left_margin,
                                   section.right_margin, section.top_margin, section.bottom_margin],
                                  [210, 297, 19.5, 19.5, 18.7, 18.7]):
                self.assertAlmostEqual(length.mm, mm, delta=.02)
            fmt = doc.styles['Normal'].paragraph_format
            self.assertEqual([v.pt for v in [fmt.line_spacing, fmt.space_before, fmt.space_after]], [15, 3, 6])
            self.assertEqual([doc.styles[n].font.size.pt for n in ['Title', 'Heading 1', 'Caption']], [22, 16, 10])
            self.assertEqual(doc.paragraphs[1].text, '개요 시험')
            self.assertTrue(doc.sections[0].header.paragraphs[0].text.endswith('20251261한서윤'))
            self.assertFalse(any(p.paragraph_format.page_break_before for p in doc.paragraphs))
            i = next(i for i,p in enumerate(doc.paragraphs) if p.text == '그림 1. 시험')
            self.assertTrue(doc.paragraphs[i-1].paragraph_format.keep_with_next)
            self.assertEqual(doc.paragraphs[i-1].paragraph_format.line_spacing, 1.0)
            self.assertEqual(doc.paragraphs[i].alignment, 1)
            self.assertEqual(doc.paragraphs[i+1].text, '해석 시험')
            table_caption = next(p for p in doc.paragraphs if p.text == '표 1. 시험')
            self.assertEqual(table_caption.alignment, 1)
            body = list(doc.element.body)
            table_position = body.index(table._tbl)
            caption_position = body.index(table_caption._p)
            self.assertEqual(caption_position, table_position + 1)
            self.assertTrue(all(x.font.size.pt == 10 for p in doc.paragraphs if p.style.name == 'Caption' for x in p.runs))
            # Any text edit after generation must fail provenance checking.
            data['title'] = 'modified'
            r.write(run / 'document.json', data)
            with self.assertRaisesRegex(ValueError, 'artifacts changed'):
                r.render(run)


if __name__ == '__main__':
    unittest.main()
