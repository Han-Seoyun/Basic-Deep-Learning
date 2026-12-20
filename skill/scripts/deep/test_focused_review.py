"""Offline acceptance contracts. No API, document composition or renderer."""
from pathlib import Path
import json
import unittest
import test_final_flow
from test_repair import r

ROOT=Path(__file__).resolve().parents[3]


class FocusedReview(unittest.TestCase):
    def setUp(self):
        fixture=test_final_flow.FinalFlow()
        fixture.setUp()
        self.b,self.data=fixture.b,fixture.data
        self.b['facts']['posthoc']={k:json.loads((ROOT/'experiment'/k/'summary.json').read_bytes())
            for k in ('candidate_context','aml_public','selectivity','stereo_sensitivity')}
        self.data['sections'][-2]['paragraphs']=['최초 우선 후보는 CHEMBL4931814이다.']

    def audit(self,text):
        self.data['overview']=text
        return r.checks.audit(self.data,self.b['facts'],self.b['citations'])['errors']

    def test_no_required_recital(self):
        self.assertFalse(self.audit('활성 예측 분석.'))
        self.data['sections'][-2]['paragraphs']=['최초 우선 후보는 CHEMBL5952135이다.','사후 대안은 CHEMBL4931814이다.']
        self.assertTrue(self.audit('개요'))

    def test_order_count_uses_original_evidence(self):
        paragraphs = self.data["sections"][-2]["paragraphs"]
        paragraphs.append("후속 유사체에서 Pareto 우선 후 유사도 적용 결과 7개를 얻었다.")
        self.assertFalse(self.audit("개요"))
        paragraphs.append("최초 Pareto 우선 후 유사도 적용 결과 3개를 얻었다.")
        self.assertTrue(self.audit("개요"))
        self.b["facts"]["science_contract"]["conclusion_invariants"]["similarity_hits"] = 3
        self.assertFalse(self.audit("개요"))

    def test_bind_by_run_and_compound(self):
        for good,bad in [('CHEMBL4931814의 최초 선별 CNNaffinity는 5.7472','5.7573'),
                         ('CHEMBL4931814의 단일 입력 CNNaffinity는 5.7573','5.7472'),
                         ('M2M_0023의 AttentiveFP pIC50은 7.320','6.541'),
                         ('brequinar의 logS는 −5.417','−1.453'),
                         ('CHEMBL4931814의 hERG는 0.280','0.248')]:
            with self.subTest(good=good):
                self.assertFalse(self.audit(good))
                self.assertTrue(self.audit(good.rsplit(' ',1)[0]+' '+bad))
        self.assertFalse(self.audit('별도 모델의 CHEMBL4931814 DHODH ExtraTrees pIC50은 6.5146이다.'))

    def test_three_topics_only(self):
        gate=r._module('semantic_gate')
        self.assertEqual(set(gate.TOPICS),{'numbers','placement','conclusion'})
        for retry in (False,True):
            payload=json.loads(gate.request_for(self.b,self.data,dict(pages=[dict(number=1)]),retry=retry)['messages'][-1]['content'])
            self.assertNotIn('posthoc',payload)
            self.assertIn('CHEMBL4931814',payload['basis']['priority'])
            self.assertLess(len(json.dumps(payload,ensure_ascii=False)),13000)
            self.assertEqual(set(payload['topics']),set(gate.TOPICS))

    def test_draft_contains_scientific_instructions(self):
        req=r.build_request(self.b)
        full=req['messages'][-1]['content']
        for t in ('과제 목표 3·4','original_ProLIF','AttentiveFP_enumerated_isomers',
                  'aml_public','new_panel','후속 실측','selectivity'):
            self.assertIn(t,full)
        self.assertNotIn('결론 본문에 명시한다',full)

