"""Network-free tests for the bounded semantic verdict retry and local evidence edits."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import local_edits
import semantic_gate as gate


class SemanticRetryTests(unittest.TestCase):
    def setUp(self):
        self.data={'title':'시험','overview':'개요','sections':[
            {'heading':'결론','paragraphs':['결론 문장'],'tables':[],'figures':[]},
            {'heading':'참고문헌','paragraphs':['[1] 기존 문헌'],'tables':[],'figures':[]}]}
        evidence={
            'experiment/source_review/course_evidence.json':{'claim_scopes':{'local':'project calculation'}},
            'experiment/ranking_study/summary.json':{'purpose':'frozen holdout ranking'},
        }
        self.bundle={'facts':{'science_contract':{'candidate':'CHEMBL4931814'}},
                     'citations':{'Sykes2016':'https://example.test/paper'},
                     'evidence':json.dumps(evidence,ensure_ascii=False)}

    def test_retry_reduces_scope_and_preserves_conclusion(self):
        self.data['overview']='중복되지 않은 개요'
        page=dict(pages=[dict(number=1)],failures=[],placements=[])
        original=gate.request_for(self.bundle,self.data,page)
        retry=gate.request_for(self.bundle,self.data,page,retry=True)
        self.assertEqual((retry['model'],retry['reasoning_effort']),(gate.MODEL,'max'))
        first=original['messages'][1]['content']
        second=retry['messages'][1]['content']
        self.assertLess(len(second),len(first))
        self.assertIn('개요',first)
        self.assertNotIn('개요',second)
        self.assertIn('결론 문장',second)
        self.assertEqual(json.loads(first)['measured_pages'],json.loads(second)['measured_pages'])

    def test_archive_bound_to_inputs_and_solar_manuscript(self):
        with tempfile.TemporaryDirectory() as folder:
            archive=Path(folder)
            for name in ('request.json','response.json'):
                (archive/name).write_text('{}',encoding='utf-8')
            for name in ('submission_checks.json','deterministic_checks.json'):
                (archive/name).write_text('{"passed":true}',encoding='utf-8')
            (archive/'review_scope.json').write_text(json.dumps(gate.review_scope(self.bundle,self.data)),encoding='utf8')
            hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in archive.iterdir()}
            gate.verify_archive(self.bundle,self.data,archive,hashes)
            with self.assertRaisesRegex(ValueError,'does not match'):
                gate.verify_archive(self.bundle,dict(self.data,overview='변경'),archive,hashes)
            with self.assertRaisesRegex(ValueError,'does not match'):
                gate.verify_archive(dict(self.bundle,evidence='{}'),self.data,archive,hashes)
            (archive/'response.json').write_text('{"changed":true}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Changed'):
                gate.verify_archive(self.bundle,self.data,archive,hashes)

    def test_local_edits_resolve_heading_and_pass_only_registered_support(self):
        findings={'passed':False,'errors':['참고문헌 문단 1 인용 오류 및 ranking 근거 오류'],'warnings':[]}
        req=local_edits.request(self.data,findings,self.bundle)
        packet=json.loads(req['messages'][1]['content'])
        self.assertEqual(set(packet['targets']),{'sections[1].paragraphs[0]'})
        self.assertEqual(packet['evidence']['approved_citations'],self.bundle['citations'])
        self.assertIn('ranking_study',packet['evidence'])
        exact={'passed':False,'errors':['sections[0].paragraphs[0] — conclusion / 오류 / 근거 x'],'warnings':[]}
        self.assertIn('sections[0].paragraphs[0]',json.loads(
            local_edits.request(self.data,exact,self.bundle)['messages'][1]['content'])['targets'])


if __name__=='__main__':
    unittest.main()
