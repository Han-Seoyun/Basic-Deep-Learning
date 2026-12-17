import json
from pathlib import Path
import tempfile
import unittest
import repeat_metrics as metrics


class Metrics(unittest.TestCase):
    def test_repeats_include_incomplete_deduplicate_and_check_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            def put(file,data):
                file.parent.mkdir(parents=True,exist_ok=True)
                file.write_bytes(json.dumps(data).encode())
            root=Path(tmp)
            profile=metrics.read(Path(__file__).resolve().parents[1]/'assets/solar-profile.json')
            for i,status in enumerate(['approved','pending','no_complete_docx']):
                folder=root/str(i)
                put(folder/'run_profile.json',dict(manifest_sha256='input',profile=profile,run_id=i))
                put(folder/'delivery.json',dict(status=status))
            run=root/'0/runs/x'
            put(run/'document.json',dict(sections=[dict(paragraphs=['X 433 1 262 81 65 7']),{}]))
            inv=dict(priority='X',six_objective=433,similarity_hits=1,analogue_flow=[262,81,65,7])
            put(run/'bundle.json',dict(facts=dict(science_contract=dict(conclusion_invariants=inv))))
            put(run/'attempt_history.json',[dict(passed=True)])
            put(run/'provenance.json',dict(solar_profile=profile,model_returned=profile['model'],
                **{k+'_sha256':metrics.digest(run/(k+'.json')) for k in ('document','bundle','attempt_history')}))
            put(run/'page_review.json',dict(docx_sha256='abc'))
            decision=dict(approve=True,conclusion_ok=True,issues=[])
            put(run/'final_decision.json',decision)
            put(run/'final_request.json',dict(reasoning_effort='max'))
            put(run/'final_response.json',dict(model=profile['model'],choices=[
                dict(finish_reason='stop',message=dict(content=json.dumps(decision)))]))
            put(root/'0/delivery.json',dict(status='approved',approved=True,sha256='abc',final_verifier=profile['model'],
                solar_final_response_sha256=metrics.digest(run/'final_response.json')))
            folders=[*root.iterdir(),root/'0']
            group=metrics.summarize(folders)['groups'][0]
            self.assertEqual((group['completed'],group['approved_rate'],group['conclusion_confirmed']),(3,1/3,1))
            put(run/'document.json',{})
            self.assertEqual(metrics.summarize(folders)['groups'][0]['approved'],0)
