"""Network-free tests for the compact Solar semantic-review packet."""
import json
import unittest

import semantic_gate as gate


class CompactSemanticPacketTests(unittest.TestCase):
    def setUp(self):
        self.data = {'title':'시험','overview':'개요','sections':[
            {'heading':'결과','paragraphs':['근거 문장'],
             'tables':[{'caption':'표 1. 결과','rows':[['A','1']]}],
             'figures':[{'caption':'그림 1. 결과','interpretation':'해석'}]}]}
        evidence = {
            'target.json': {'target':'DHODH'},
            'experiment/research_analysis/split_integrity.json': {'overlap':0},
            'large/raw/table.csv': 'x' * 100000,
        }
        self.bundle = {'facts':{'science_contract':{'candidate':'CHEMBL4931814'}},
                       'citations':{'source':'https://example.test'},
                       'evidence':json.dumps(evidence,ensure_ascii=False)}

    def test_experiment_note_is_reviewed_separately_from_conclusion(self):
        self.data["sections"].extend([
            {"heading":"결론", "paragraphs":["후보 판단"]},
            {"heading":"실험 과정의 시행착오와 개선 결과", "paragraphs":["보충 계산"]},
            {"heading":"참고문헌", "paragraphs":["[1]"]}])
        self.bundle["facts"]["course_focus"] = {"failures":{"filter_failures":{"initial_REINVENT_invalid":53}},
                                               "generation":{"invalid":15}}
        for retry in (False, True):
            packet = gate.request_for(self.bundle,self.data,
                dict(pages=[dict(number=1)],failures=[],placements=[]), retry=retry)
            data = json.loads(packet["messages"][1]["content"])
            self.assertEqual(data["claims"]["sections[1].paragraphs[0]"],"후보 판단")
            self.assertEqual(data["claims"]["sections[2].paragraphs[0]"],"보충 계산")
            self.assertEqual(data["basis"]["experiment_note"]["generation"]["invalid"],15)

    def test_packet_sends_only_decision_scope_after_measurement(self):
        self.data['sections'].append({'heading':'참고문헌','paragraphs':['[1]']})
        page = dict(pages=[dict(number=1),dict(number=2)],failures=[],
                    placements=[dict(number=1,page=1,caption_page=1,interpretation_page=1),
                                dict(number=1,page=1,caption_page=2,data_row_pages=[1,2])])
        request=gate.request_for(self.bundle,self.data,page)
        self.assertGreater(request['max_tokens'], 40960)  # both smaller ceilings exhausted by reasoning
        self.assertIn('Make one pass', request['messages'][0]['content'])
        self.assertGreater(gate.request_for(self.bundle,self.data,page,retry=True)['max_tokens'],request['max_tokens'])
        packet=json.loads(request['messages'][1]['content'])
        self.assertNotIn('manuscript',packet)
        self.assertEqual(packet['measured_pages'],[1,2])
        self.assertEqual(packet['placement']['figure_pages'],[1])
        self.assertEqual(packet['placement']['table_end_pages'],[2])
        self.assertNotIn('large/raw/table.csv',str(request))
        self.assertNotIn('valid_locations',str(request))
        self.assertLess(len(request['messages'][1]['content']),10000)
        self.assertIn('근거 문장',str(packet))
        page['placements'][0]['caption_page']=2
        with self.assertRaises(ValueError):
            gate.request_for(self.bundle,self.data,page)

    def test_actual_course_source_and_missing_evidence(self):
        evidence = {key: {'present': True} for key in gate.SUPPORT_KEYS}
        course = {'holdout_enrichment': {'test_n': 253, 'active_n': 194, 'models': {'A': [[1,3,2]]}}}
        evidence['experiment/source_review/course_evidence.json'] = course
        self.bundle['facts']['course'] = course
        self.bundle['evidence'] = json.dumps(evidence)
        self.assertNotIn('experiment/ranking_study/summary.json', gate.SUPPORT_KEYS)
        gate.validate_support(self.bundle)
        support = json.loads(self.bundle['evidence'])
        self.assertEqual(support['experiment/source_review/course_evidence.json'], course)
        del evidence['target.json']
        self.bundle['evidence'] = json.dumps(evidence)
        with self.assertRaisesRegex(ValueError, 'target.json'):
            gate.validate_support(self.bundle)
        evidence['target.json'] = {'target': 'DHODH'}
        course['holdout_enrichment'].pop('models')
        self.bundle['evidence'] = json.dumps(evidence)
        with self.assertRaisesRegex(ValueError, 'holdout_enrichment'):
            gate.validate_support(self.bundle)
