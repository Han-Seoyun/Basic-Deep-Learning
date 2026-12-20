"""Replay evidence must reflect actual exhibits and stay out of publication decisions."""
import json
from pathlib import Path
import tempfile
import unittest
import course_audit as audit


class CourseAuditTests(unittest.TestCase):
    def fixture(self):
        registry = {key:dict(columns=["ID", "값"], rows=[["CHEMBL1", i]])
                    for i,key in enumerate(("initial","followup","candidates","model_card"))}
        data = {"sections":[{"tables":[dict(spec, caption="표") for spec in registry.values()],
                             "figures":[{"path":"experiment/a.png"}]},
                            {"paragraphs":["CHEMBL1"]}, {"paragraphs":[]}]}
        sources = {"tables":{k:{"generator":"a","sources":[{"path":"experiment/x.csv"}]}
                             for k in registry},
                   "figures":{"experiment/a.png":{"generator":"a","sources":[{"path":"experiment/x.csv"}]}}}
        bundle = {"table_registry":registry, "facts":{"final_candidate":{"id":"CHEMBL1"},
                  "course":{"candidate_trace":{"id":"CHEMBL1","state_id":"CHEMBL1_s1","row_id":5}}}}
        return data,sources,bundle

    def test_actual_fields_and_order_matter(self):
        data,sources,b=self.fixture()
        packet=audit.exhibits(data,b,sources,{"placements":[]})
        self.assertTrue(packet["core_matches"])
        self.assertEqual(packet["linked_tables"],4)
        self.assertEqual(packet["linked_figures"],1)
        data["sections"][0]["tables"][0]["rows"]=[["CHEMBL1", 10]]
        faulty=audit.exhibits(data,b,sources,{"placements":[]})
        self.assertFalse(faulty["core_matches"])
        self.assertEqual(faulty["linked_tables"],3)
        self.assertNotEqual(faulty["evidence_sha256"],packet["evidence_sha256"])

    def test_caption_and_wording_can_change_but_id_and_ledger_must_match(self):
        data,sources,b=self.fixture()
        ref=audit.exhibits(data,b,sources,{})
        data["sections"][0]["tables"][1]["caption"]="다른 제목"
        data["sections"][-2]["paragraphs"]=["후보 CHEMBL1을 선택했다."]
        self.assertEqual(audit.exhibits(data,b,sources,{})["evidence_sha256"],ref["evidence_sha256"])
        data["sections"][-2]["paragraphs"]=["CHEMBL10"]
        self.assertFalse(audit.exhibits(data,b,sources,{})["core_matches"])

    def test_no_request_secret_in_index(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            req=folder/"runs/x/attempts/1/request.json"
            req.parent.mkdir(parents=True)
            req.write_text(json.dumps(dict(model="m",reasoning_effort="max",messages=["private text"])))
            info=audit.requests(folder)
            self.assertEqual(len(info),1)
            self.assertNotIn("private text",str(info))
            self.assertEqual(info[0]["path"],"runs/x/attempts/1/request.json")
            self.assertEqual(info[0]["sha256"],audit.digest(req))

    def test_bad_optional_archive_does_not_prevent_delivery(self):
        import run_submission as app
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            req=folder/"runs/x/attempts/1/request.json"
            req.parent.mkdir(parents=True)
            (folder/"run_profile.json").write_text("{}")
            req.write_text("broken")
            app.record_delivery(folder,status="pending",file="checkpoint.docx")
            self.assertEqual(app.read(folder/"delivery.json")["status"],"pending")
