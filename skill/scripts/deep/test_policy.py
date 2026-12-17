"""Check the exact policy on every kind of model request, without a network call."""
import unittest
import test_final_flow as fixtures
from test_repair import r

class SolarPolicyTests(unittest.TestCase):
    def setUp(self):
        self.md=(r.SKILL_ROOT/'SKILL.md').read_text(encoding='utf8')
        self.extract=r._module('evidence_packet').solar_policy

    def test_no_silent_truncation(self):
        start,end='<!-- SOLAR:BEGIN -->','<!-- SOLAR:END -->'
        for bad in ('',self.md+start,self.md+end,end+start,self.md.replace('512K','')):
            with self.assertRaises(ValueError):
                self.extract(bad)
        policy=self.extract('host-only\n'+self.md.replace(end,'\n추가 단락\n'+end))
        self.assertNotIn('host-only',policy)
        self.assertTrue(policy.endswith('추가 단락'))

    def test_policy_in_draft_repairs_and_reviews(self):
        fixture=fixtures.FinalFlow()
        fixture.setUp()
        policy=self.extract(self.md)
        b=dict(fixture.b,solar_policy=policy,instructions='FILE: SKILL.md\n'+policy+'\n')
        findings={'errors':['개요 — 오류']}
        gate=r._module('semantic_gate')
        for req in (r.build_request(b),r.repair_request(b,'{}',findings,2),
                    r.edits.request(fixture.data,findings,b),gate.request_for(b,fixture.data),
                    gate.retry_request_for(b,fixture.data)):
            self.assertEqual(req['model'],'solar-mini-4-5-261203')
            self.assertEqual(req['reasoning_effort'],'max')
            self.assertEqual(req['messages'][0]['content'].count(policy),1)
