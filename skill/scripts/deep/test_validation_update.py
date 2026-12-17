"""Synthetic API transport and regression probes. No network, no report text."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('offline_report',Path(__file__).with_name('report.py'))
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

class ValidationTests(unittest.TestCase):
    def test_forbidden_mutations(self):
        for phrase in ["3D 준비 완료 2,507개", "hERG는 0.279", 
                       "대각선 아래는 예측과 실측의 일치 정도", "Tanimoto > 0.40", "최종 7개 scaffold"]:
            with self.subTest(phrase=phrase):
                err=[]
                r.checks.check_research([("문단",phrase)],[{"paragraphs":[]}],{},err)
                self.assertTrue(err)
        err=[]
        r.checks.check_research([("문단","3D 준비 완료 2,509개, hERG는 0.280, Tanimoto ≥ 0.40")],[{"paragraphs":[]}],{},err)
        self.assertFalse(err)

    def test_legacy_style_issues_are_advisory(self):
        for sample in ["쓰지 않는다","활동 예측","우선순위를 제시할 뿐이다"]:
            errors,warnings=[],[]
            r.checks.check_text([("문단",sample)],errors,warnings)
            self.assertFalse(errors)
            self.assertTrue(warnings)

    def test_05_regressions(self):
        for sample in ['2,596개 구조에 대해 GNINA docking', 'IC50(nM)의 음의 로그값',
                       'Pareto를 먼저 계산한 뒤 유사도를 적용하면 AttentiveFP에서 15개',
                       '유사도를 먼저 적용하면 모든 목적에서 8개']:
            errors=[]
            r.checks.check_research([('문단',sample)],[{'paragraphs':[]}],{},errors)
            self.assertTrue(errors,sample)
        errors=[]
        r.checks.check_research([('문단','활성 통과 2,596개 중 2,509개 구조에 GNINA docking을 적용했다. Pareto를 먼저 계산한 뒤 유사도를 적용하면 1개가 남는다.')],[{'paragraphs':[]}],{},errors)
        self.assertFalse(errors)

    def test_missing_mandatory_method(self):
        err=[]
        r.checks.check_research([], [{"paragraphs":[]}], r.checks.METHODS, err)
        self.assertEqual(len(err),4)
        refs=[f'[{i}] {k} {url}' for i,(k,url) in enumerate(r.checks.METHODS.items(),1)]
        blocks=[('문단',f'{m} [{n}]') for n,m in enumerate(r.checks.METHODS,1)]
        err=[]
        r.checks.check_research(blocks,[{"paragraphs":refs}],r.checks.METHODS,err)
        self.assertFalse(err)

    def test_real_oof_and_swapped_values(self):
        from copy import deepcopy
        evidence=Path(__file__).resolve().parents[3]/'experiment/validation_figures/evidence.json'
        v=r.checks.validation_contract(json.loads(evidence.read_bytes()))
        self.assertEqual(v['n'],1396)
        self.assertEqual(v['rows'],[['AttentiveFP','0.973','1.237'],['ExtraTrees','0.940','1.083']])
        self.assertEqual(v['screening_evidence'],[9693,15901,2632,2596])
        facts={'validation_contract':v,'model_evaluation':{'models':{}}}
        bad=deepcopy(v)
        bad['rows'][0][1:]=bad['rows'][0][1:][::-1]
        with patch.object(r.checks,'evidence_tables',return_value=[]):
            for tables,accepted in [([v],True),([],False),([bad],False),([v,v],False)]:
                errors=[]
                r.checks.check_tables(tables,facts,errors)
                self.assertEqual(not errors,accepted)

    def test_only_solar_can_correct(self):
        def answer(i):
            return io.BytesIO(json.dumps(dict(model=r.MODEL,id=str(i),usage={},choices=[
                dict(finish_reason='stop',message={'content':json.dumps({'fixture':i})})])).encode())
        for accept in (True,False):
            audits=[dict(passed=False,errors=['fixture'],warnings=[]),dict(passed=accept,errors=[],warnings=[])]
            audits.extend(dict(passed=False,errors=['fixture'],warnings=[]) for _ in range(r.SOLAR_MAX_ATTEMPTS-2))
            with tempfile.TemporaryDirectory() as tmp, patch.object(r.urllib.request,'urlopen',side_effect=[answer(i) for i in range(r.SOLAR_MAX_ATTEMPTS)]) as http, patch.object(r,'validate_submission'), patch.object(r.checks,'instructions',return_value='fixture'), patch.object(r.checks,'audit',side_effect=audits):
                out=Path(tmp)
                bundle={'instructions':'fixture','evidence':'[]','figures':[],'facts':{},'citations':{}}
                if accept:
                    req,_,data=r.validated_response(bundle,'fake',out)
                    self.assertEqual(data,dict(fixture=1))
                    repair=json.loads(req['messages'][1]['content'].split('\n',1)[1])
                    self.assertEqual(json.loads(repair['prior_draft']),dict(fixture=0))
                else:
                    with self.assertRaises(ValueError):
                        r.validated_response(bundle,'fake',out)
                self.assertEqual(http.call_count,2 if accept else r.SOLAR_MAX_ATTEMPTS)
                for call in http.call_args_list:
                    req=json.loads(call.args[0].data)
                    self.assertEqual((req['model'],req['reasoning_effort']),(r.MODEL,'max'))
                self.assertEqual(len(json.loads((out/'attempt_history.json').read_bytes())),http.call_count)

if __name__=='__main__':
    unittest.main()
