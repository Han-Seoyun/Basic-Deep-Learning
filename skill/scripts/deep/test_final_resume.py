"""Offline feedback round-trip. Synthetic fragments only. No network or Word."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import test_final_flow as fixtures
from test_repair import r,answer

spec=importlib.util.spec_from_file_location('delivery',Path(__file__).resolve().parents[1]/'run_submission.py')
app=importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


class FinalFeedback(unittest.TestCase):
    def setUp(self):
        sample=fixtures.FinalFlow()
        sample.setUp()
        self.b,self.data=sample.b,sample.data
        self.b.setdefault('missing_roles',[])
        self.b.setdefault('hashes',{})
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name).resolve()
        self.run=self.work/'report/runs/sample'
        self.state=self.work/'report/orchestration/demo/state.json'
        app.save(self.state,{})
        for p in (patch.object(r,'ROOT',self.work),patch.object(r,'load_api_key',return_value='offline'),
                  patch.object(r,'inside',return_value=Path(__file__)),patch.dict(os.environ,UPSTAGE_API_KEY='offline',
                  DHODH_PENDING_DOCX='')):
            p.start()
            self.addCleanup(p.stop)
        with patch('urllib.request.urlopen',side_effect=[answer(json.dumps(self.data))]):
            r.generate(self.b,'demo')
        orig,=(self.work/'report/runs').iterdir()
        self.run=orig
        self.doc=self.work/'sample.bin'
        self.doc.write_bytes(b'measurement fixture')

    def measured(self,*args):
        run=self.run
        app.save(self.state,dict(report_run=run.relative_to(self.work).as_posix(),
                                report_generation='rendered_needs_measurement_review'))
        app.save(run/'layout_trials.json',dict(selected='0',scores=[[False,0,0,1]]))
        app.save(run/'page_review.json',dict(docx_sha256=app.digest(self.doc),failures=[],
                page_count=1,pages=[dict(number=1,bottom_whitespace_ratio=.12)]))
        app.save(run/'layout_validation.json',dict(docx_sha256=app.digest(self.doc)))
        return self.doc

    def decision(self,approve):
        return answer(json.dumps(dict(approve=approve,conclusion_ok=True,reviewed_pages=[1],
            rationale='합성 검증',issues=[] if approve else ['overview 개요의 표현을 바로잡는다.'])))

    def invoke(self,*args):
        self.assertEqual(args,(app.SCRIPT,'generate','--harness-run','demo','--run',str(self.run)))
        r.generate(self.b,'demo',resume=self.run)

    def test_rejection_resumes_original_solar_content_then_rechecks_everything(self):
        changed='교정된 검증 자료'
        edit=answer(json.dumps(dict(edits=[dict(path='overview',value=changed)])))
        with patch.object(app,'fit',side_effect=self.measured) as measured,patch(
                'urllib.request.urlopen',side_effect=[self.decision(False),edit,self.decision(True)]) as api:
            doc,signature=app.finish_review(self.work,self.run,self.invoke,'demo')
        self.assertEqual((api.call_count,measured.call_count),(3,2))
        self.assertEqual(doc,self.doc)
        self.assertEqual(signature,app.digest(self.run/'final_response.json'))
        self.assertEqual(app.read(self.run/'document.json'),dict(self.data,overview=changed))
        self.assertEqual(app.read(self.run/'first_review/document.json'),self.data)
        self.assertEqual(app.read(self.run/'attempts/2/patch_source.json'),{'attempt':1})
        self.assertEqual(app.read(self.run/'attempts/2/revision_feedback.json')['stage'],'final')
        self.assertFalse(list(self.work.rglob('*.docx')))
        with patch('urllib.request.urlopen') as api:
            with self.assertRaises(ValueError):
                r.generate(self.b,'demo',resume=self.run)
            api.assert_not_called()

    def test_verdict_length_retries_verdict_only_and_checks_all_pages(self):
        self.measured()
        with patch('urllib.request.urlopen',side_effect=[answer('',finish='length'),self.decision(True)]) as api:
            app.final_approval(self.run,self.doc)
        self.assertEqual(api.call_count,2)
        self.assertEqual(app.read(self.run/'final_request.json')['reasoning_effort'],'max')
        self.assertEqual(len(app.read(self.run/'attempt_history.json')),1)
        first=app.read(self.run/'first_final_request.json')['messages'][-1]['content']
        retry=app.read(self.run/'final_request.json')['messages'][-1]['content']
        self.assertLess(len(retry),len(first))

    def test_output_exhaustion_never_rewrites_or_approves(self):
        with patch.object(app,'fit',side_effect=self.measured) as measured,patch(
                'urllib.request.urlopen',side_effect=[answer('',finish='length'),answer('',finish='length')]) as api:
            with self.assertRaisesRegex(ValueError,'Incomplete Solar final verdict'):
                app.finish_review(self.work,self.run,self.invoke,'demo')
        self.assertEqual((measured.call_count,api.call_count),(1,2))
        self.assertTrue((self.run/'page_review.json').exists())
        self.assertFalse((self.run/'final_decision.json').exists())
        self.assertFalse((self.run/'revision_feedback.json').exists())

    def test_layout_feedback_is_bounded_and_cannot_self_approve(self):
        def rejected(*args):
            self.measured()
            raise app.ReviewObjection('layout',['21쪽'])
        with patch.object(app,'fit',side_effect=rejected) as measurements,patch(
                'urllib.request.urlopen',side_effect=[answer(json.dumps(dict(self.data,title='교정된 시험')))]) as api:
            with self.assertRaises(app.ReviewObjection):
                app.finish_review(self.work,self.run,self.invoke,'demo')
        self.assertEqual((api.call_count,measurements.call_count),(1,2))
        self.assertFalse((self.run/'final_decision.json').exists())
        self.assertEqual(app.read(self.run/'revision_feedback.json')['stage'],'layout')

    def test_wrong_model_has_no_retry(self):
        self.measured()
        import io
        invalid=json.loads(self.decision(True).read())
        invalid['model']='unexpected'
        with patch('urllib.request.urlopen',return_value=io.BytesIO(json.dumps(invalid).encode())) as api:
            with self.assertRaisesRegex(ValueError,'Unexpected final verifier'):
                app.final_approval(self.run,self.doc)
            self.assertEqual(api.call_count,1)
