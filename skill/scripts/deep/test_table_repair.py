"""Offline tests for missing evidence tables, numbering and bounded repairs."""
import copy
import json
import unittest
from test_repair import r
import test_final_flow


class TableRepair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = test_final_flow.FinalFlow()
        f.setUp()
        cls.b = dict(f.b, table_registry=r.checks.table_registry(f.b['facts']))
        cls.data = f.data

    def test_registered_links_reconstruct_all_registered_values(self):
        data = copy.deepcopy(self.data)
        registry = self.b['table_registry']
        self.assertEqual(len(registry), 8)
        self.assertEqual(registry['initial']['columns'], ['단계','건수','기준'])
        criteria = str(registry['initial']['rows'])
        for label in ('logP', 'MW', 'HBA', 'HBD', 'TPSA', 'logS', 'AMES', 'hERG', 'DILI'):
            self.assertIn(label, criteria)
        adme = {'table_id':'adme','caption':'표 1. 흡수·대사 예측','after_paragraph':1}
        fixture = {'sections':[dict(paragraphs=['보조 예측'], tables=[adme])]}
        normalized = r.normalize(fixture, self.b)
        self.assertEqual(normalized['sections'][0]['tables'][0]['rows'], registry['adme']['rows'])
        self.assertNotIn('rows', adme)
        self.assertEqual(registry['adme']['rows'], [
            ['PAMPA_NCATS', '0.9835', '0.5372', '+0.4464'],
            ['CYP3A4 억제', '0.0511', '0.0214', '+0.0297'],
            ['CYP2D6 억제', '0.0201', '0.0418', '-0.0217'],
        ])
        for table in data['sections'][0]['tables']:
            key, = [key for key, spec in registry.items() if spec['columns'] == table['columns']]
            table.pop('columns')
            table.pop('rows')
            table['table_id'] = key
        normalized = r.normalize(data, self.b)
        self.assertEqual(normalized, self.data)
        self.assertEqual(r.normalize(normalized, self.b), normalized)
        self.assertTrue(r.checks.audit(normalized, self.b['facts'], self.b['citations'])['passed'])
        bad = data['sections'][0]['tables'][0]
        bad['rows'] = [['wrong']]
        with self.assertRaises(ValueError):
            r.normalize(data, self.b)
        bad.pop('rows')
        bad['table_id'] = 'unregistered'
        with self.assertRaises(ValueError):
            r.normalize(data, self.b)

    def test_two_missing_tables_only_need_solar_captions(self):
        reg = self.b['table_registry']
        data = dict(title='검증',overview='개요',sections=[
            dict(heading='최초 선별',paragraphs=['확대 입력과 ChEMBL 처리 행을 집계했다.'],
                 tables=[dict(reg['order'],caption='표 3. 순서',after_paragraph=1)]),
            dict(heading='검증',paragraphs=['scaffold와 assay 5-fold OOF의 RMSE를 비교했다.'],
                 tables=[dict(reg['controls'],caption='표 7. 대조군',after_paragraph=1)]),
            dict(heading='결론',paragraphs=['결과']),dict(heading='참고문헌',paragraphs=[])])
        draft = r.normalize(data,self.b)
        errors = []
        tables = [t for s in draft['sections'] for t in s.get('tables',[])]
        self.assertEqual([t['caption'] for t in tables],['표 1. 순서','표 2. 대조군'])
        r.checks.check_tables(tables+[reg['followup']],self.b['facts'],errors)
        self.assertEqual(len(errors),2)
        req = r.edits.request(draft,dict(errors=errors),self.b)
        packet = json.loads(req['messages'][1]['content'])
        self.assertEqual(packet['unresolved_errors'],[])
        self.assertEqual([v['table_id'] for v in packet['targets'].values()],['initial','oof'])
        self.assertNotIn('course_evidence',packet['evidence'])
        names = ['첫 집계','분할 검증']
        patch = dict(edits=[dict(path=p,value=c) for p,c in zip(packet['targets'],names)])
        result = r.normalize(r.edits.apply(draft,req,patch),self.b)
        corrected = [t for s in result['sections'] for t in s.get('tables',[])]
        errors = []
        r.checks.check_tables(corrected+[reg['followup']],self.b['facts'],errors)
        self.assertEqual(errors,[])
        self.assertEqual(len(corrected),4)
        self.assertEqual(draft['sections'][0]['paragraphs'],result['sections'][0]['paragraphs'])
        retry = r.edits.retry_truncated(req,81920)
        self.assertNotEqual(req['messages'][1],retry['messages'][1])
        self.assertEqual(r.normalize(r.edits.apply(draft,retry,dict(values=names)),self.b),result)
        for invalid in (dict(values=names[:1]),dict(values=[{},'표']),dict(values=['','표'])):
            with self.assertRaises(ValueError):
                r.edits.apply(draft,retry,invalid)

    def test_ambiguous_cross_reference_does_not_get_repointed(self):
        data = dict(sections=[dict(paragraphs=['표 2에 제시했다.'],
                                    tables=[dict(caption='표 3. 비교',after_paragraph=1)])])
        self.assertEqual(r.normalize(data,self.b),data)

    def test_partial_recovery_retains_complete_reference(self):
        part = r._module('partial_output').extract(
            '{"title":"시험","overview":"개요","sections":[{"heading":"검증",'
            '"paragraphs":["문장"],"tables":[{"table_id":"oof","caption":"표 1. 검증",'
            '"after_paragraph":1},{"table_id":"initial","caption":"중단')
        self.assertEqual(r.normalize(part,self.b)['sections'][0]['tables'][0]['rows'],
                         self.b['facts']['validation_contract']['rows'])
