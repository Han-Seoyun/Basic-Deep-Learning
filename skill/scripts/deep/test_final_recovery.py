"""Offline regressions for interrupted Solar edits and unapproved delivery."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document
from test_repair import answer, r


class Recovery(unittest.TestCase):
    def test_two_local_repairs_without_rewriting_the_document(self):
        paths = ['experiment/validation_figures/'+name+'.png'
                 for name in ('matched_sampling','domain_validation','resource_profile')]
        refs = {'REINVENT4':'https://example.org/r',
                'MOSES molecular generation benchmark and IntDiv metric':'https://example.org/m'}
        data = dict(title='시험',overview='개요',sections=[
            dict(heading='자원',paragraphs=['계산 비용, 메모리 RSS와 추론 시간을 비교했다.'],
                 figures=[dict(path=paths[0],caption='그림 2. REINVENT4와 Mol2Mol의 IntDiv',
                               interpretation='측정값',after_paragraph=1)]),
            dict(heading='참고문헌',paragraphs=[f'[{i}] {n}. {u}' for i,(n,u) in enumerate(refs.items(),1)])])
        b = dict(figures=paths,required_figures=r.edits.required_figures(paths),
                 evidence=json.dumps({'experiment/validation_figures/evidence.json':{'benchmark':[1]}}),
                 citations=refs,instructions='fixture',facts={'science_contract':{}})
        doc = r.normalize(data,b)
        self.assertTrue(doc['sections'][0]['figures'][0]['caption'].startswith('그림 1'))
        errors = ['핵심 검증 그림 필요 — resource_profile',
                  '절 1 그림 1 — 주장에 primary source 인용 누락 — MOSES molecular generation benchmark and IntDiv metric: [2] 필요']
        req = r.edits.request(doc,dict(errors=errors),b)
        packet = json.loads(req['messages'][-1]['content'])
        self.assertEqual(packet['unresolved_errors'],[])
        targets = packet['targets']
        self.assertEqual(len(targets),2)
        caption = 'sections[0].figures[0].caption'
        self.assertEqual(targets[caption]['required_citations'],[1,2])
        insertion = next(k for k in targets if k != caption)
        self.assertEqual(targets[insertion]['path'],paths[2])
        edits = [dict(path=caption,value=targets[caption]['original']+' [1, 2]'),
                 dict(path=insertion,value=dict(caption='메모리',interpretation='측정값을 비교했다.'))]
        fixed = r.normalize(r.edits.apply(doc,req,dict(edits=edits)),b)
        figures = fixed['sections'][0]['figures']
        self.assertEqual({f['path'] for f in figures},{paths[0],paths[2]})
        self.assertTrue(all(f['caption'].startswith(f'그림 {i}') for i,f in enumerate(figures,1)))
        edits[-1]['value']['path'] = 'other.png'
        with self.assertRaises(ValueError):
            r.edits.apply(doc,req,dict(edits=edits))

    def test_length_retries_the_same_patch_with_more_room(self):
        data = dict(title='T',overview='O',sections=[dict(paragraphs=['P'],tables=[dict(caption='표 2. T')])])
        b = dict(instructions='test',evidence='{}',figures=[],facts=dict(science_contract={}),citations={})
        bad = dict(passed=False,errors=['표 1 캡션 번호 불일치'],warnings=[])
        ok = dict(passed=True,errors=[],warnings=[])
        edit = dict(path='sections[0].tables[0].caption',value='표 1. T')
        verdict = dict(checks=dict.fromkeys(r._module('semantic_gate').TOPICS,True),issues=[])
        responses = [answer(json.dumps(data)),answer('',finish='length'),
                     answer(json.dumps(dict(values=[edit['value']]))),answer(json.dumps(verdict))]
        with TemporaryDirectory() as td, patch.object(r.checks,'instructions',return_value=''), \
                patch.object(r,'validate_submission'), patch.object(r.checks,'audit',side_effect=[bad,ok]), \
                patch('urllib.request.urlopen',side_effect=responses) as api:
            run = Path(td)
            _,_,accepted = r.validated_response(b,'fixture',run)
            self.assertEqual(api.call_count,4)
            requests = [json.loads((run/f'attempts/{i}/request.json').read_bytes()) for i in (2,3)]
            self.assertEqual([x['max_tokens'] for x in requests],[32768,49152])
            initial, retry = [json.loads(x['messages'][1]['content']) for x in requests]
            self.assertEqual(initial['base_sha256'],retry['base_sha256'])
            self.assertEqual(initial['targets'],retry['targets'])
            self.assertEqual(retry['response_format'],'ordered_values')
            self.assertEqual(json.loads((run/'attempt_history.json').read_bytes())[1]['outcome'],'patch_length')
            self.assertEqual(accepted,r.edits.replay(run/'attempts/3',r.solar_document))

    def test_partial_saved_and_never_replaces_complete(self):
        data = dict(title='시험',overview='시험 개요',sections=[dict(heading='절',paragraphs=['보존한 문단입니다.'])])
        text = json.dumps(data,ensure_ascii=False)
        b = dict(figures=[],hashes={},citations={})
        with TemporaryDirectory() as td:
            run = Path(td)
            target = run/'fixture.docx'
            def save(i,partial):
                folder = run/'attempts'/str(i)
                folder.mkdir(parents=True)
                resp = json.load(answer(text[:-6] if partial else text, 'length' if partial else 'stop'))
                r.write(folder/'response.json',resp)
                r.checkpoint(run,b,resp,i,target,recover=partial)
                return json.loads((run/'checkpoint.json').read_bytes())
            self.assertTrue(save(1,True)['partial'])
            doc = Document(target)
            self.assertIn('부분 원고',doc.sections[0].header.paragraphs[0].text)
            self.assertIn('보존한 문단',' '.join(p.text for p in doc.paragraphs))
            complete = save(2,False)
            self.assertFalse(complete['partial'])
            self.assertEqual(save(3,True),complete)
            self.assertEqual(r.digest(target),complete['sha256'])
