import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from docx import Document
from PIL import Image
import report as r


class Presentation(TestCase):
    def setUp(self):
        self.b=dict(figures=['a/01_activity.png'],citations={'A':'https://a','B':'https://b'})
        self.data=dict(title='시험',overview='표 1에 제시한다 [2].',sections=[
            dict(heading='비교',paragraphs=['근거 [1, 2].','해석.'],
                figures=[dict(path='a/01activity.png',caption='그림 1. 시험',interpretation='설명',after_paragraph=1)],
                tables=[dict(caption='표 1. 첫 자료',columns=['번호'],rows=[['111']],after_paragraph=2),
                        dict(caption='표 2. 둘째 자료',columns=['번호'],rows=[['222']],after_paragraph=1)]),
            dict(heading='참고문헌',paragraphs=['[1] A https://a','[2] B https://b'])])

    def test_order_crosslinks_and_idempotence(self):
        d=r.normalize(self.data,self.b)
        self.assertEqual(d,r.normalize(d,self.b))
        self.assertEqual(d['sections'][0]['tables'][0]['rows'],[['222']])
        self.assertEqual(d['overview'],'표 2에 제시한다 [1].')
        self.assertEqual(d['sections'][0]['paragraphs'][0],'근거 [2, 1].')
        self.assertEqual(d['sections'][-1]['paragraphs'][0],'[1] B https://b')
        self.assertEqual(d['sections'][0]['figures'][0]['path'],'a/01_activity.png')
        self.assertEqual(self.data['sections'][0]['tables'][0]['rows'],[['111']])

    def test_ambiguous_inputs_are_not_guessed(self):
        self.b['figures'].append('a/01-activity.png')
        self.data['overview']='표 1–2 비교 [3]'
        d=r.normalize(self.data,self.b)
        self.assertEqual(d,self.data)
        with self.assertRaises(ValueError):
            r.validate_document(d,self.b['figures'])

    def test_replay_uses_normalized_base_and_immutable_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            run=Path(folder)
            def save(i,data):
                r.write(run/str(i)/'response.json',dict(model=r.MODEL,choices=[dict(
                    finish_reason='stop',message=dict(content=json.dumps(data)))]))
            save(1,self.data)
            d=r.normalize(self.data,self.b)
            self.b.update(facts={'science_contract':{}})
            req=r.edits.request(d,{'errors':['절 1 문단 2 — 오류']},self.b)
            r.write(run/'2/request.json',req)
            r.write(run/'2/patch_source.json',{'attempt':1})
            save(2,{'edits':[{'path':'sections[0].paragraphs[1]','value':'수정.'}]})
            d['sections'][0]['paragraphs'][1]='수정.'
            self.assertEqual(r.replay_document(run/'2',self.b),d)

    def test_pending_last_resort_keeps_tables_images_and_captions(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(r,'ROOT',Path(folder)),patch.object(r,'compose',side_effect=ValueError('layout')):
            run=Path(folder)
            (run/'a').mkdir()
            key=self.b['figures'][0]
            Image.new('RGB',(20,20),'white').save(run/key)
            self.b['hashes']={key:r.digest(run/key)}
            result=dict(model=r.MODEL,choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.data)))])
            r.write(run/'attempts/1/response.json',result)
            r.checkpoint(run,self.b,result,1,run/'pending.docx')
            doc=Document(run/'pending.docx')
            self.assertEqual((len(doc.tables),len(doc.inline_shapes)),(2,1))
            self.assertEqual(doc.styles['Normal'].font.size.pt,11)
            self.assertEqual([p.alignment for p in doc.paragraphs if p.style.name=='Caption'],[1,1,1])
            self.assertIn('검증 대기',doc.sections[0].header.paragraphs[0].text)

    def test_named_protocol_value_must_match(self):
        facts={'model_evaluation':{'models':{}},'final_candidate':{'predictions':{},'id':'x'},
               'validation_contract':{'rows':[['AttentiveFP','0.973','1.237']]}}
        errors=[]
        r.checks.check_quantities([('본문','AttentiveFP의 assay OOF RMSE는 0.973이다.')],facts,errors)
        self.assertTrue(any('1.237' in e for e in errors))
