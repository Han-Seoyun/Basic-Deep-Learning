"""Network-free tests for the compact Solar semantic-review packet."""
import copy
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

    def test_packet_retains_manuscript_and_hashes_omitted_evidence(self):
        request=gate.request_for(self.bundle,self.data)
        packet=json.loads(request['messages'][1]['content'])
        self.assertEqual(request['max_tokens'],24000)
        self.assertEqual(packet['manuscript'],self.data)
        self.assertNotIn('large/raw/table.csv',packet['evidence']['support'])
        self.assertIn('large/raw/table.csv',packet['evidence']['item_sha256'])
        self.assertLess(len(request['messages'][1]['content']),10000)

        changed=copy.deepcopy(self.bundle)
        raw=json.loads(changed['evidence']); raw['large/raw/table.csv']='y'*100000
        changed['evidence']=json.dumps(raw)
        packet2=json.loads(gate.request_for(changed,self.data)['messages'][1]['content'])
        self.assertNotEqual(packet['evidence']['full_evidence_sha256'],
                            packet2['evidence']['full_evidence_sha256'])

    def test_actual_course_source_and_missing_evidence(self):
        evidence = {key: {'present': True} for key in gate.SUPPORT_KEYS}
        course = {'holdout_enrichment': {'test_n': 253, 'active_n': 194, 'models': {'A': [[1,3,2]]}}}
        evidence['experiment/source_review/course_evidence.json'] = course
        self.bundle['facts']['course'] = course
        self.bundle['evidence'] = json.dumps(evidence)
        self.assertNotIn('experiment/ranking_study/summary.json', gate.SUPPORT_KEYS)
        gate.validate_support(self.bundle)
        support = gate._compact_evidence(self.bundle)['support']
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

    def test_rejection_requires_exact_location_and_bounded_text(self):
        checks={key:key!='writing' for key in gate.TOPICS}
        def response(where,error='구체 오류'):
            verdict={'checks':checks,'issues':[{'topic':'writing','where':where,
                       'error':error,'evidence':'sections[0] 근거'}]}
            return {'model':gate.MODEL,'choices':[{'finish_reason':'stop',
                    'message':{'content':json.dumps(verdict,ensure_ascii=False)}}]}
        valid=gate._locations(self.data)
        self.assertFalse(gate.inspect_result(response('sections[0].paragraphs[0]'),valid)['passed'])
        with self.assertRaisesRegex(ValueError,'exact manuscript location'):
            gate.inspect_result(response('결과 부분'),valid)
        with self.assertRaisesRegex(ValueError,'Overlong'):
            gate.inspect_result(response('sections[0]','오류'*300),valid)


if __name__ == '__main__':
    unittest.main()
