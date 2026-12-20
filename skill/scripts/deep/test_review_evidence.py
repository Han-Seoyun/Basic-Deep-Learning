"""Regression fixtures for scoped Solar review. No inference or report output."""
import json
import unittest
import test_final_flow
from test_repair import r


class ReviewEvidence(unittest.TestCase):
    def setUp(self):
        sample = test_final_flow.FinalFlow()
        sample.setUp()
        self.b = sample.b
        self.b['facts'].setdefault('decision_evidence', {}).update(
            candidate_comparison={'A': {'CNNscore': .921, 'ChemBERTa_pIC50': 6.109},
                                  'B': {'CNNscore': .884, 'ChemBERTa_pIC50': 7.21}},
            generation_sets={'evaluation': 262, 'matched': '3 seeds'},
            final_analogue_structure_units={'connectivities': 5})
        self.b['facts']['course'] = {'model_registry': [
            ['AttentiveFP', '', '', '', 'primary activity gate', ''],
            ['ExtraTrees', '', '', '', 'independent representation gate', '']]}
        self.body = [
            '배경 설명만 담은 문단이다.' * 80,
            'ExtraTrees가 주 활성 게이트로 선택됐다.',
            'CPU와 CUDA에서 Chemprop의 추론 시간이 가장 짧았다.',
            '두 후보의 CNNscore와 CNNaffinity가 대안 쪽에서 모두 높았다.',
            'ChemBERTa 예측은 두 후보 모두 6 근처다.',
            '후속에서는 네 목적 중 일부가 단일 후보를 남겼다.',
            'Mol2Mol의 3 seed에서 IntDiv를 비교하였다.',
            '이 별도 실험은 후속 계산 평가의 입력일 뿐이다.',
            '두 후보의 PAMPA 점수와 CYP2D6 억제 점수를 비교했다.',
            '대안을 지배한 물질의 유사도는 낮았다.']
        self.data = dict(overview='개요만', sections=[
            dict(paragraphs=self.body, figures=[dict(path='docking_controls.png',
                 caption='그림 1. 대조군', interpretation='활성 순위 평균과 CNNaffinity 추가의 차이를 보여 준다.')]),
            dict(paragraphs=['CHEMBL4931814가 최초 조건의 우선 후보다.']),
            dict(paragraphs=['인용 문헌의 CNNscore는 검토 원고가 아니다.'])])
        self.gate = r._module('semantic_gate')

    def payload(self, retry=False):
        req = self.gate.request_for(self.b, self.data, dict(pages=[dict(number=1)]), retry=retry)
        return json.loads(req['messages'][-1]['content'])

    def test_real_comparison_paths_survive_short_review(self):
        for retry in (False, True):
            packet = self.payload(retry)
            claims = packet['claims']
            for i, text in enumerate(self.body[1:], 1):
                self.assertEqual(claims[f'sections[0].paragraphs[{i}]'], text)
            self.assertIn('sections[0].figures[0].interpretation', claims)
            self.assertNotIn('sections[0].paragraphs[0]', claims)
            self.assertFalse(any(k.startswith('sections[2]') for k in claims))
            basis = packet['basis']
            self.assertIn('7.21', str(basis['candidate_comparison']))
            self.assertIn('primary activity gate', str(basis['model_roles']))
            self.assertIn('followup', str(basis['order_counts']))
            self.assertIn('3 seeds', str(basis['generation_sets']))
            self.assertIn('0.9275', str(basis['control_auroc']))
            self.assertIn('Chemprop', str(basis['benchmark_ms']))
            self.assertNotIn('posthoc', basis)
            self.assertEqual(set(packet['topics']), {'numbers', 'placement', 'conclusion'})

    def test_many_similar_fields_do_not_hide_late_evidence(self):
        self.body[:0] = ['모델 비교에서 CPU 추론 시간은 다르다.' * 9] * 90
        packet = self.payload()
        self.assertIn(self.body[-1], packet['claims'].values())
        self.assertIn(self.body[-3], packet['claims'].values())
        self.assertLess(len(json.dumps(packet, ensure_ascii=False)), 13000)

    def test_patch_is_local_and_supplies_comparison_for_the_original_field(self):
        issue = 'sections[0].paragraphs[4] — 대안 수치 교정'
        req = r.edits.request(self.data, {'errors':[issue]}, self.b)
        packet = json.loads(req['messages'][-1]['content'])
        self.assertEqual(list(packet['targets']), ['sections[0].paragraphs[4]'])
        self.assertIn('7.21', str(packet['evidence']))
        self.assertNotIn('new_panel', str(packet['evidence']))

    def test_sampling_correction_avoids_the_unrelated_posthoc_panel(self):
        self.b['facts']['posthoc'] = {'candidate_context': {'new_panel': ['unrelated']}}
        issue = 'sections[0].paragraphs[7] — 후속 계산 평가의 입력 집합 확인'
        req = r.edits.request(self.data, {'errors':[issue]}, self.b)
        evidence = json.loads(req['messages'][-1]['content'])['evidence']
        self.assertIn('generation_sets', evidence['decision_evidence'])
        self.assertNotIn('new_panel', str(evidence))
        self.assertNotIn('required_tables', evidence['science_contract'])

    def test_reference_heading_variants_do_not_force_a_new_draft(self):
        for heading in ('8. 참고 문헌', '참고문헌 (References)', 'References'):
            self.data['sections'][-1]['heading'] = heading
            result = r.normalize(self.data, self.b)
            self.assertEqual(result['sections'][-1]['heading'], '참고문헌')
            self.assertEqual(self.data['sections'][-1]['heading'], heading)
            self.assertEqual(r.normalize(result,self.b),result)
        self.data['sections'][-1]['heading'] = '문헌과 한계'
        self.assertEqual(r.normalize(self.data, self.b)['sections'][-1]['heading'], '문헌과 한계')

    def test_a_missing_preferred_asset_is_advisory(self):
        sample = test_final_flow.FinalFlow()
        sample.setUp()
        for s in sample.data['sections']:
            s['figures'] = [f for f in s.get('figures', []) if 'resource_profile' not in f['path']]
        checks = r.checks.audit(sample.data, sample.b['facts'], sample.b['citations'])
        self.assertTrue(checks['passed'], checks['errors'])
        self.assertIn('resource_profile', str(checks['warnings']))
