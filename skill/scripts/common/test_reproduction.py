"""Synthetic offline audit tests; no Solar API or course data."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from check_reproduction import load_manifest, compare


class ReproductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make_run(self, name, value=12, content='n\n12\n'):
        root = self.root / name
        root.mkdir()
        source = root / 'evidence.csv'
        source.write_text(content)
        data = {'schema_version': 1, 'files': [{'path': 'evidence.csv',
                'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}],
                'facts': [{'id': 'count', 'value': value, 'unit': 'unique structures',
                           'evidence': ['evidence.csv']}]}
        manifest = root / 'reproduction.json'
        manifest.write_text(json.dumps(data))
        return manifest, data

    def test_frozen_evidence_and_facts_match_independent_copy(self):
        a, _ = self.make_run('a')
        b, _ = self.make_run('b')
        self.assertEqual(compare(load_manifest(a), load_manifest(b)), [])

    def test_changed_fact_and_source_are_reported(self):
        a, _ = self.make_run('a')
        b, _ = self.make_run('b', value=13, content='n\n13\n')
        reasons = {d['reason'] for d in compare(load_manifest(a), load_manifest(b))}
        self.assertEqual(reasons, {'value_changed', 'evidence_hashes_changed'})

    def test_tampering_and_unregistered_reference_fail(self):
        a, data = self.make_run('a')
        (a.parent / 'evidence.csv').write_text('altered')
        with self.assertRaises(ValueError):
            load_manifest(a)
        b, data = self.make_run('b')
        data['facts'][0]['evidence'] = ['absent.csv']
        b.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            load_manifest(b)

    def test_missing_and_zero_differ(self):
        a, _ = self.make_run('a', value=None)
        b, _ = self.make_run('b', value=0)
        self.assertTrue(compare(load_manifest(a), load_manifest(b)))

    def test_outside_run_paths_are_rejected(self):
        a, data = self.make_run('a')
        data['files'][0]['path'] = '../outside.csv'
        (self.root / 'outside.csv').write_text('n\n12\n')
        a.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            load_manifest(a)


if __name__ == '__main__':
    unittest.main()
