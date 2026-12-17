"""Network-free tests for the bounded semantic verdict retry and local evidence edits."""
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import local_edits
import semantic_gate as gate


def response(content, finish='stop', model=gate.MODEL):
    return io.BytesIO(json.dumps({'model':model,'choices':[{
        'finish_reason':finish,'message':{'content':content}}]}).encode())


def accepted():
    return json.dumps({'checks':dict.fromkeys(gate.TOPICS,True),'issues':[]},ensure_ascii=False)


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

    def test_malformed_first_verdict_gets_one_compact_max_retry(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
                gate.urllib.request,'urlopen',side_effect=[response('{'),response(accepted())]) as api:
            archive=Path(folder)
            result=gate.review(self.bundle,self.data,'key',archive,timeout=10)
            self.assertTrue(result['passed'])
            self.assertEqual(api.call_count,2)
            retry=json.loads((archive/'semantic_retry_request.json').read_bytes())
            self.assertEqual((retry['model'],retry['reasoning_effort'],retry['max_tokens']),
                             (gate.MODEL,'max',49152))
            packet=json.loads(retry['messages'][1]['content'])
            self.assertEqual(packet['manuscript_sha256'],gate._digest(self.data))
            self.assertIn('experiment/source_review/course_evidence.json',packet['evidence']['support'])

    def test_length_and_timeout_are_retryable_but_wrong_model_and_rejection_are_not(self):
        for first in (response('{',finish='length'),TimeoutError('timed out')):
            with self.subTest(first=type(first).__name__), tempfile.TemporaryDirectory() as folder, patch.object(
                    gate.urllib.request,'urlopen',side_effect=[first,response(accepted())]) as api:
                self.assertTrue(gate.review(self.bundle,self.data,'key',Path(folder),timeout=10)['passed'])
                self.assertEqual(api.call_count,2)
        with tempfile.TemporaryDirectory() as folder, patch.object(
                gate.urllib.request,'urlopen',return_value=response(accepted(),model='wrong')) as api:
            with self.assertRaises(gate.SemanticModelError):
                gate.review(self.bundle,self.data,'key',Path(folder),timeout=10)
            self.assertEqual(api.call_count,1)
        rejected=json.dumps({'checks':{**dict.fromkeys(gate.TOPICS,True),'writing':False},'issues':[
            {'topic':'writing','where':'overview','error':'모호함','evidence':'overview'}]},ensure_ascii=False)
        with tempfile.TemporaryDirectory() as folder, patch.object(
                gate.urllib.request,'urlopen',return_value=response(rejected)) as api:
            self.assertFalse(gate.review(self.bundle,self.data,'key',Path(folder),timeout=10)['passed'])
            self.assertEqual(api.call_count,1)

    def test_retry_archive_replays_identical_inputs(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
                gate.urllib.request,'urlopen',side_effect=[response('{',finish='length'),response(accepted())]):
            archive=Path(folder)
            gate.review(self.bundle,self.data,'key',archive,timeout=10)
            for name in ('request.json','response.json'):
                (archive/name).write_text('{}',encoding='utf-8')
            for name in ('submission_checks.json','deterministic_checks.json'):
                (archive/name).write_text('{"passed":true}',encoding='utf-8')
            hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in archive.iterdir()}
            gate.verify_archive(self.bundle,self.data,archive,hashes)
            changed=dict(self.data,overview='변경')
            with self.assertRaisesRegex(ValueError,'does not match'):
                gate.verify_archive(self.bundle,changed,archive,hashes)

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
