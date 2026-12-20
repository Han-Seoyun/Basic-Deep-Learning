import importlib.util
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("course_sources", ROOT / "skill/scripts/course_sources.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class CourseSourcesTests(unittest.TestCase):
    def test_all_registered_figures_and_tables_are_source_bound(self):
        data = module.build()
        indexed = {x["path"] for x in json.loads((ROOT / "experiment/figures/dhodh/index.json").read_bytes())["selected_figures"]}
        indexed |= {x["path"] for x in json.loads((ROOT / "experiment/validation_figures/index.json").read_bytes())["figures"]}
        self.assertTrue(indexed <= data["figures"].keys())
        self.assertEqual(set(data["tables"]), {"initial", "followup", "oof", "candidates", "order",
                                                "ablation", "controls", "adme", "model_card"})
        for group in (data["figures"], data["tables"]):
            for item in group.values():
                self.assertTrue(item["generator"].startswith("skill/scripts/"))
                self.assertTrue(item["sources"])
                self.assertTrue(all(source["columns"] for source in item["sources"]))

    def test_generated_file_matches_builder(self):
        saved = json.loads((ROOT / module.OUTPUT).read_bytes())
        self.assertEqual(saved, module.build())


if __name__ == "__main__":
    unittest.main()
