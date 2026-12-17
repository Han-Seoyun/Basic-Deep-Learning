import copy
import json
import tempfile
import unittest
from pathlib import Path

import local_edits


PROLIF = 'https://doi.org/10.1186/s13321-021-00548-6'
CHEMBL = 'https://doi.org/10.1186/s13321-020-00456-1'


def draft():
    return {
        'title': '제목',
        'overview': '개요',
        'sections': [
            {
                'heading': '결과',
                'paragraphs': ['ProLIF 상호작용을 비교했다.', '둘째 문단'],
                'tables': [{
                    'caption': '표 1. 결과',
                    'columns': ['Model', 'RMSE'],
                    'rows': [['A', '1.0'], ['B', '1.2']],
                }],
            },
            {
                'heading': '참고문헌',
                'paragraphs': [f'[1] ProLIF interaction fingerprints. {PROLIF}'],
            },
        ],
    }


def bundle():
    return {
        'facts': {'science_contract': {'fixed': True}},
        'evidence': '{}',
        'citations': {
            'ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)': PROLIF,
            'ChEMBL Structure Pipeline (Bento et al., 2020)': CHEMBL,
        },
    }


class TargetedTableTests(unittest.TestCase):
    def test_targets_and_applies_header_row_cell_and_heading(self):
        data = draft()
        findings = {'errors': [
            'sections[0].heading: 명확성 오류',
            '절 1 표 1 열 제목 2 오류',
            '절 1 표 1 자료 2 열 2 오류',
        ]}
        req = local_edits.request(data, findings, bundle())
        packet = json.loads(req['messages'][-1]['content'])
        expected = {
            'sections[0].heading',
            'sections[0].tables[0].columns[1]',
            'sections[0].tables[0].rows[1][1]',
        }
        self.assertEqual(expected, set(packet['targets']))
        patch = {'edits': [
            {'path': 'sections[0].heading', 'value': '분석 결과'},
            {'path': 'sections[0].tables[0].columns[1]', 'value': 'RMSE (kcal/mol)'},
            {'path': 'sections[0].tables[0].rows[1][1]', 'value': '1.20'},
        ]}
        changed = local_edits.apply(data, req, patch)
        self.assertEqual('분석 결과', changed['sections'][0]['heading'])
        self.assertEqual('RMSE (kcal/mol)', changed['sections'][0]['tables'][0]['columns'][1])
        self.assertEqual('1.20', changed['sections'][0]['tables'][0]['rows'][1][1])
        self.assertEqual('1.0', changed['sections'][0]['tables'][0]['rows'][0][1])

    def test_mixed_localized_and_unlocalized_errors_keep_safe_target(self):
        data = draft()
        req = local_edits.request(data, {'errors': [
            '절 1 표 1 자료 1 열 2 수치 표기 오류',
            '문서 어딘가의 정체불명 오류',
        ]}, bundle())
        packet = json.loads(req['messages'][-1]['content'])
        self.assertEqual({'sections[0].tables[0].rows[0][1]'}, set(packet['targets']))
        self.assertEqual(['문서 어딘가의 정체불명 오류'], packet['unresolved_errors'])
        self.assertTrue(packet['requires_full_audit'])
        self.assertIn('audited again', req['messages'][0]['content'])

    def test_rejects_unauthorized_table_edit(self):
        data = draft()
        req = local_edits.request(data, {'errors': ['절 1 표 1 자료 1 열 2 오류']}, bundle())
        with self.assertRaisesRegex(ValueError, 'Unauthorized'):
            local_edits.apply(data, req, {'edits': [
                {'path': 'sections[0].tables[0].rows[1][1]', 'value': '9.9'},
            ]})


class CitationPatchTests(unittest.TestCase):
    def test_missing_primary_source_requires_body_and_controlled_append(self):
        data = draft()
        data['sections'][0]['paragraphs'][0] = 'ChEMBL Structure Pipeline으로 구조를 표준화했다.'
        issue = '참고문헌 누락 — ChEMBL Structure Pipeline (Bento et al., 2020) primary source'
        req = local_edits.request(data, {'errors': [issue]}, bundle())
        packet = json.loads(req['messages'][-1]['content'])
        append_path = 'sections[1].paragraphs[+1]'
        self.assertEqual({'sections[0].paragraphs[0]', append_path}, set(packet['targets']))
        self.assertEqual('append_reference', packet['targets'][append_path]['operation'])
        changed = local_edits.apply(data, req, {'edits': [
            {'path': 'sections[0].paragraphs[0]',
             'value': 'ChEMBL Structure Pipeline으로 구조를 표준화했다 [1, 2].'},
            {'path': append_path,
             'value': f'[2] ChEMBL Structure Pipeline (Bento et al., 2020). {CHEMBL}'},
        ]})
        self.assertEqual(2, len(changed['sections'][1]['paragraphs']))
        self.assertTrue(changed['sections'][1]['paragraphs'][1].startswith('[2]'))

    def test_rejects_unregistered_or_wrongly_numbered_append(self):
        data = draft()
        data['sections'][0]['paragraphs'][0] = 'ChEMBL Structure Pipeline을 사용했다.'
        req = local_edits.request(data, {'errors': [
            '참고문헌 누락 ChEMBL Structure Pipeline (Bento et al., 2020)'
        ]}, bundle())
        with self.assertRaisesRegex(ValueError, 'registered reference'):
            local_edits.apply(data, req, {'edits': [
                {'path': 'sections[0].paragraphs[0]', 'value': 'ChEMBL Structure Pipeline [2]'},
                {'path': 'sections[1].paragraphs[+1]',
                 'value': '[9] ChEMBL Structure Pipeline (Bento et al., 2020). https://evil.invalid'},
            ]})

    def test_append_requires_matching_inline_citation(self):
        data = draft()
        data['sections'][0]['paragraphs'][0] = 'ChEMBL Structure Pipeline을 사용했다.'
        req = local_edits.request(data, {'errors': [
            '참고문헌 누락 ChEMBL Structure Pipeline (Bento et al., 2020)'
        ]}, bundle())
        with self.assertRaisesRegex(ValueError, 'in-text citation'):
            local_edits.apply(data, req, {'edits': [
                {'path': 'sections[0].paragraphs[0]', 'value': 'ChEMBL Structure Pipeline을 사용했다.'},
                {'path': 'sections[1].paragraphs[+1]',
                 'value': f'[2] ChEMBL Structure Pipeline (Bento et al., 2020). {CHEMBL}'},
            ]})

    def test_unused_source_is_not_appended_without_body_context(self):
        self.assertIsNone(local_edits.request(draft(), {'errors': [
            '참고문헌 누락 ChEMBL Structure Pipeline (Bento et al., 2020)'
        ]}, bundle()))

    def test_full_source_name_does_not_match_generic_chembl(self):
        data = draft()
        data['sections'][0]['paragraphs'] = [
            'ChEMBL assay를 정리했다.',
            'ChEMBL Structure Pipeline으로 구조를 표준화했다.',
        ]
        req = local_edits.request(data, {'errors': [
            '참고문헌 누락 ChEMBL Structure Pipeline (Bento et al., 2020)'
        ]}, bundle())
        targets = json.loads(req['messages'][-1]['content'])['targets']
        self.assertIn('sections[0].paragraphs[1]', targets)
        self.assertNotIn('sections[0].paragraphs[0]', targets)

    def test_numbered_body_paragraph_is_not_reference(self):
        data = draft()
        data['sections'][0]['paragraphs'][0] = f'[1] ProLIF interaction fingerprints로 비교했다. {PROLIF}'
        existing, _ = local_edits._reference_state(data, bundle()['citations'])
        key = 'ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)'
        self.assertEqual('sections[1].paragraphs[0]', existing[key][1])

    def test_explicit_paragraph_location_prevents_broad_alias_match(self):
        data = draft()
        data['sections'][0]['paragraphs'] = ['ProLIF 첫 문단', 'ProLIF 둘째 문단']
        issue = ('절 1 문단 2 — 인용 오류 — '
                 'ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)')
        req = local_edits.request(data, {'errors': [issue]}, bundle())
        targets = json.loads(req['messages'][-1]['content'])['targets']
        self.assertEqual({'sections[0].paragraphs[1]'}, set(targets))

    def test_existing_reference_targets_body_without_duplicate_append(self):
        data = draft()
        issue = '인용 오류 — ProLIF interaction fingerprints (Bouysset and Fiorucci, 2021)'
        req = local_edits.request(data, {'errors': [issue]}, bundle())
        packet = json.loads(req['messages'][-1]['content'])
        self.assertEqual({'sections[0].paragraphs[0]'}, set(packet['targets']))


class ReplayAndBudgetTests(unittest.TestCase):
    def test_max_reasoning_and_patch_share_the_output_limit(self):
        req = local_edits.request(draft(), {'errors': ['절 1 표 1 자료 1 열 2 오류']}, bundle())
        self.assertEqual(32768, req['max_tokens'])
        retry = local_edits.retry_truncated(req, 81920)
        self.assertEqual(49152, retry['max_tokens'])
        self.assertNotEqual(retry['messages'][1], req['messages'][1])
        self.assertEqual(req['reasoning_effort'], retry['reasoning_effort'])

    def test_replay_normalizes_full_document_after_patch(self):
        data = draft()
        req = local_edits.request(data, {'errors': ['절 1 표 1 자료 1 열 2 오류']}, bundle())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = root / '1', root / '2'
            first.mkdir(); second.mkdir()
            (first / 'response.json').write_text(json.dumps({
                'model': req['model'], 'choices': [{
                    'finish_reason': 'stop', 'message': {'content': json.dumps(data, ensure_ascii=False)}
                }]
            }), encoding='utf-8')
            patch = {'edits': [{'path': 'sections[0].tables[0].rows[0][1]', 'value': '1.00'}]}
            (second / 'response.json').write_text(json.dumps({
                'model': req['model'], 'choices': [{
                    'finish_reason': 'stop', 'message': {'content': json.dumps(patch, ensure_ascii=False)}
                }]
            }), encoding='utf-8')
            (second / 'patch_source.json').write_text('{"attempt":1}', encoding='utf-8')
            (second / 'request.json').write_text(json.dumps(req, ensure_ascii=False), encoding='utf-8')
            calls = []
            def normalize(value):
                calls.append(copy.deepcopy(value))
                value = copy.deepcopy(value)
                value['normalized'] = True
                return value
            result = local_edits.replay(second, json.loads, normalize=normalize)
            self.assertEqual('1.00', result['sections'][0]['tables'][0]['rows'][0][1])
            self.assertTrue(result['normalized'])
            self.assertEqual(1, len(calls))


if __name__ == '__main__':
    unittest.main()
