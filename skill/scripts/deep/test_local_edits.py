import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_repair import r, answer


class Corrections(unittest.TestCase):
    def setUp(self):
        self.data = dict(title='T',overview='O',sections=[dict(paragraphs=['P'], tables=[dict(caption='표 2. T')])])
        self.b = dict(instructions='test',evidence='{}',figures=[],facts=dict(science_contract={}),citations={})
        self.bad = dict(passed=False,errors=['표 1 캡션 번호 불일치'],warnings=[])
        self.edit = dict(path='sections[0].tables[0].caption',value='표 1. T')

    def test_only_allowed_fields(self):
        req = r.edits.request(self.data,self.bad,self.b)
        for edits in [[],[self.edit]*2,[dict(self.edit,path='title')],[dict(self.edit,value='')]]:
            with self.assertRaises(ValueError):
                r.edits.apply(self.data,req,dict(edits=edits))
        with self.assertRaises(ValueError):
            r.edits.apply(dict(self.data,title='other'),req,dict(edits=[self.edit]))

    def flow(self, verdict):
        ok = dict(passed=True,errors=[],warnings=[])
        semantic = [verdict, verdict] if isinstance(verdict,Exception) else [verdict]
        with tempfile.TemporaryDirectory() as folder, patch.object(r.checks,'instructions',return_value=''), \
                patch.object(r,'validate_submission'),patch.object(r.checks,'audit',side_effect=[self.bad,ok]), \
                patch('urllib.request.urlopen',side_effect=[answer(json.dumps(self.data)),
                       answer(json.dumps(dict(edits=[self.edit]))),*semantic]) as api:
            run=Path(folder)
            if isinstance(verdict,Exception):
                with self.assertRaisesRegex(ValueError,'after 2 attempts'):
                    r.validated_response(self.b,'fixture',run)
            else:
                _,raw,accepted=r.validated_response(self.b,'fixture',run)
                self.assertIn('edits',raw['choices'][0]['message']['content'])
                self.assertEqual(accepted,r.edits.replay(run/'attempts/2',r.solar_document))
                self.assertEqual(accepted['sections'][0]['tables'][0]['caption'],'표 1. T')
                self.assertEqual(self.data['sections'][0]['tables'][0]['caption'],'표 2. T')
            self.assertEqual(api.call_count,4 if isinstance(verdict,Exception) else 3)

    def test_replay(self):
        self.flow(answer(json.dumps(dict(checks=dict.fromkeys(r._module('semantic_gate').TOPICS,True),issues=[]))))

    def test_timeout_gets_one_verdict_retry_without_reauthoring(self):
        self.flow(TimeoutError())

    def test_comparator(self):
        facts=dict(model_evaluation=dict(models={}),final_candidate=dict(id='CHEMBL4931814',
                   predictions=dict(AttentiveFP_pIC50=6.5411)),science_contract=dict(required_tables=[
                   dict(columns=['ID','AttentiveFP pIC50','ExtraTrees pIC50'],
                   rows=[['CHEMBL4931814','6.5411','6.4947'],['CHEMBL5952135','6.4919','7.4045']])]))
        for x,y,bad in [('6.4919','6.5411',False),('6.5432','6.5411',True),('6.4919','6.4000',True)]:
            text=f'CHEMBL5952135는 비교 물질이다. AttentiveFP pIC50은 {x}로 CHEMBL4931814({y})와 비슷하며 CHEMBL4931814의 값과 비교했다.'
            errors=[]
            r.checks.check_quantities([('test',text)],facts,errors)
            self.assertEqual(bool(errors),bad,errors)
