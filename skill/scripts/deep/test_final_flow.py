"""Network-free acceptance test using frozen data and deliberately artificial fragments."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_science_guard as sg
from test_repair import r, answer

class FinalFlow(unittest.TestCase):
    def setUp(self):
        sg.ScienceGuardTests.setUpClass()
        sample=sg.ScienceGuardTests()
        _,sections=sample.minimal_document()
        sys.path.insert(0,str(sg.ROOT/'skill/scripts'))
        try:
            import prepare_analysis as pa
        finally:
            sys.path.pop(0)
        facts=dict(sample.facts,science_contract=sample.contract,
                   validation_contract=r.checks.validation_contract(sample.extra))
        paths=['domain_validation.png','resource_profile.png']
        self.b=dict(instructions='fixture',evidence='{}',figures=paths,facts=facts,citations=pa.CITATIONS)
        if os.getenv('DHODH_ISOLATED_AUDIT')=='1':
            self.b=json.loads(next((sg.ROOT/'report/orchestration').glob('*/preflight.json')).read_bytes())
            paths=[next(p for p in self.b['figures'] if p.endswith(name)) for name in paths]
            self.assertEqual(self.b['citations'],pa.CITATIONS)
            self.assertEqual(self.b['facts']['science_contract'],json.loads(json.dumps(sample.contract)))
        first=sections[0]
        for _,cols,rows in r.checks.evidence_tables(facts):
            first['tables'].append(dict(columns=cols,rows=rows))
        cv=facts['validation_contract']
        first['tables'].append(dict(columns=cv['columns'],rows=cv['rows']))
        for i,t in enumerate(first['tables'],1):
            t.update(caption=f'표 {i}. 검증 자료',after_paragraph=2)
        for i,p in enumerate(paths,1):
            first['figures'].append(dict(path=p,caption=f'그림 {i}. 검증 자료',interpretation='오차 하한 시험',after_paragraph=i))
        for i,(name,_,_) in enumerate(r._module('citation_guard').PRIMARY_RULES,1):
            first['paragraphs'].append(f'검증 항목 {name} [{i}].')
            sections[-1]['paragraphs'].append(f'[{i}] {name}. {pa.CITATIONS[name]}')
        first['paragraphs'].append('적용 범위 90% 하한 GPU RSS MiB AttentiveFP Pareto 목적 CHEMBL5952135 redocking.')
        sections[-2]['paragraphs'][0]=sections[-2]['paragraphs'][0].replace('유사도 기준','유사도 ≥ 0.40 기준')
        self.data=dict(title=self.b.get('report_title','검증 시험'),overview='검증 자료',sections=json.loads(json.dumps(sections)))

    def test_shorter_request_preserves_key_evidence_and_policy(self):
        b = self.b
        if not b.get('table_registry'):
            self.skipTest('Full input checked by isolated replay')
        original, retry = r.build_request(b), r.build_request(b, reduced=True)
        self.assertLess(sum(len(m['content']) for m in retry['messages']),
                        sum(len(m['content']) for m in original['messages']))
        self.assertEqual(retry['reasoning_effort'], 'max')
        self.assertEqual(retry['messages'][0]['content'].count(b['solar_policy']), 1)
        body = retry['messages'][1]['content']
        self.assertIn(json.dumps(b['facts']['decision_evidence'], ensure_ascii=False), body)
        for key in (*b['table_registry'], *b['figures'], 'original_ProLIF', 'aml_public', 'selectivity',
                    '공통 통과 조건', 'ΔpIC50', 'primary_minus_alternative_ADMET', '숫자 열거 대신'):
            self.assertIn(key, body)

    def test_gate(self):
        b,data=self.b,self.data
        r.validate_document(data,b['figures'])
        result=r.checks.audit(data,b['facts'],b['citations'])
        self.assertEqual(result['errors'],[])
        gate=r._module('semantic_gate')
        with tempfile.TemporaryDirectory() as f, patch('urllib.request.urlopen',side_effect=[
                answer(json.dumps(data))]) as api:
            run=Path(f)
            accepted=r.validated_response(b,'fixture',run)[2]
            history=json.loads((run/'attempt_history.json').read_bytes())
            self.assertEqual([x['outcome'] for x in history],['passed'])
            self.assertEqual(api.call_count,1)
            self.assertEqual(accepted,data)
            archive=run/'attempts/1'
            gate.verify_archive(b,accepted,archive,history[-1]['hashes'])
            with self.assertRaises(ValueError):
                gate.verify_archive(b,dict(data,title='교정 검증 시험'),archive,history[-1]['hashes'])
            self.assertFalse(list(run.rglob('*.docx')))

    def test_invalid_anchor_and_swapped_scores(self):
        first=self.data['sections'][0]
        first['figures'][0]['after_paragraph']=3
        with self.assertRaises(ValueError):
            r.validate_document(self.data,self.b['figures'])
        first['figures'][0]['after_paragraph']=1
        row=first['tables'][-1]['rows'][0]
        row[1],row[2]=row[2],row[1]
        self.assertFalse(r.checks.audit(self.data,self.b['facts'],self.b['citations'])['passed'])

    def test_stuck_repair_cannot_publish(self):
        self.data['sections'][-2]['paragraphs'][0]='결론 누락 시험'
        draft=json.dumps(self.data)
        with tempfile.TemporaryDirectory() as folder, patch('urllib.request.urlopen',
                side_effect=[answer(draft),answer(draft)]) as api:
            with self.assertRaisesRegex(ValueError,'after 2 attempts'):
                r.validated_response(self.b,'fixture',Path(folder))
            self.assertEqual(api.call_count,2)
            self.assertFalse(list(Path(folder).rglob('semantic_request.json')))

    def test_only_solar_can_release(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('submission',sg.ROOT/'skill/scripts/run_submission.py')
        app=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(app)
        with tempfile.TemporaryDirectory() as f, patch.dict(os.environ,UPSTAGE_API_KEY='fixture'):
            run=Path(f)
            doc=run/'fixture.bin'
            doc.write_bytes(b'layout fixture')
            with patch('urllib.request.urlopen',return_value=answer(json.dumps(self.data))):
                _,_,data=r.validated_response(self.b,'fixture',run)
            app.save(run/'document.json',data)
            app.save(run/'bundle.json',self.b)
            app.save(run/'page_review.json',dict(docx_sha256=app.digest(doc),failures=[],
                page_count=2,pages=[dict(number=1),dict(number=2)]))
            app.save(run/'layout_validation.json',dict(docx_sha256=app.digest(doc)))
            ok=dict(approve=True,conclusion_ok=True,issues=[],reviewed_pages=[1,2],rationale='시험')
            for update in [dict(approve=False),dict(conclusion_ok=False),dict(reviewed_pages=[1]),dict(issues=['불일치']),{}]:
                with patch('urllib.request.urlopen',return_value=answer(json.dumps({**ok,**update}))):
                    if update:
                        with self.assertRaises(ValueError):
                            app.final_approval(run,doc)
                    else:
                        self.assertEqual(app.final_approval(run,doc),app.digest(run/'final_response.json'))
            req=app.read(run/'final_request.json')
            self.assertEqual((req['model'],req['reasoning_effort']),(r.MODEL,'max'))
            if 'solar_policy' in self.b:
                self.assertEqual(req['messages'][0]['content'].count(self.b['solar_policy']),1)

    def test_rejected_and_timeout_preserve_docx(self):
        from docx import Document
        data=dict(self.data)
        data['sections']=[dict(heading='검증 시험',paragraphs=['저장 동작 시험'],tables=[],figures=[])]
        b=dict(self.b,hashes=self.b.get('hashes',{}))
        draft=json.dumps(data)
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)
            pending=run/'pending.docx'
            with patch('urllib.request.urlopen',side_effect=[answer(draft),TimeoutError(),answer(draft)]):
                with self.assertRaisesRegex(ValueError,'Solar validation failed'):
                    r.validated_response(b,'fixture',run,pending)
            saved=Document(pending)
            self.assertIn('검증 대기',saved.sections[0].header.paragraphs[0].text)
            self.assertIn('저장 동작 시험',[p.text for p in saved.paragraphs])
            self.assertFalse(list(run.rglob('layout_warning.json')))
            self.assertFalse(json.loads((run/'checkpoint.json').read_bytes())['approved'])
            original=pending.read_bytes()
            r.checkpoint(run,b,json.loads(answer(draft,finish='length').read()),3,pending)
            self.assertEqual(pending.read_bytes(),original)
            # A transport failure no longer implies a third paid full rewrite.
            r.write(run/'attempts/3/response.json',json.loads(answer(draft).read()))
            with patch.object(r,'compose',side_effect=ValueError('font')):
                r.checkpoint(run,b,json.loads(answer(draft).read()),3,pending)
            self.assertIn('저장 동작 시험',[p.text for p in Document(pending).paragraphs])

    def test_attachment_entry(self):
        import importlib.util
        import subprocess
        root=sg.ROOT
        spec=importlib.util.spec_from_file_location('attachment_entry',root/'skill/scripts/reproduce.py')
        entry=importlib.util.module_from_spec(spec)
        with patch('subprocess.run') as launch:
            spec.loader.exec_module(entry)
            launch.assert_not_called()
            with patch.object(entry,'prepare') as prep, patch('os.chdir'):
                entry.main([])
                prep.assert_called_once()
                launch.assert_not_called()
                entry.main(['--generate'])
                launch.assert_called_once()
                self.assertEqual(launch.call_args.kwargs['cwd'],root)
                self.assertEqual(launch.call_args.args[0][-2:],[str(root/'skill/scripts/run_submission.py'),'--generate'])
        env=dict(os.environ)
        env.pop('UPSTAGE_API_KEY',None)
        # Exercise the missing-key branch in a disposable project only.
        import shutil
        from docx import Document
        with tempfile.TemporaryDirectory() as folder:
            fixture = Path(folder)
            scripts = fixture/'skill/scripts'
            scripts.mkdir(parents=True)
            for name in ('reproduce.py','run_submission.py','workspace_space.py'):
                shutil.copyfile(root/'skill/scripts'/name,scripts/name)
            proc=subprocess.run([sys.executable,'-B',str(scripts/'reproduce.py'),'--generate'],
                                cwd=fixture/'skill',capture_output=True,env=env)
            self.assertNotEqual(proc.returncode,0)
            self.assertIn(b'UPSTAGE_API_KEY',proc.stderr)
            record, = (fixture/'experiment/report_audit').glob('*/delivery.json')
            status = json.loads(record.read_bytes())
            self.assertEqual(status['status'],'no_complete_docx')
            self.assertFalse(status['approved'])
            self.assertNotIn('file',status)
            receipt = Document(fixture/'report'/status['diagnostic_file'])
            self.assertIn('연구 원고 미확보',receipt.paragraphs[1].text)
        self.assertEqual(json.loads((root/'experiment/reproduction.json').read_bytes())['workflow'],'skill/SKILL.md')
        guide=(root/'skill/SKILL.md').read_text('utf8')
        self.assertIn('첨부 자료로 보고서 재현',guide)
        self.assertNotIn('--generate',guide)
