"""Offline regression tests for the autonomous Solar correction harness."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import urllib.error


SPEC = importlib.util.spec_from_file_location('repair_report', Path(__file__).with_name('report.py'))
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)


def answer(content, finish='stop', response_id='fixture'):
    return io.BytesIO(json.dumps({
        'model': r.MODEL, 'id': response_id, 'usage': {},
        'choices': [{'finish_reason': finish, 'message': {'content': content}}],
    }).encode())


class RepairHarnessTests(unittest.TestCase):
    def setUp(self):
        self.bundle = {
            'instructions': 'skill instructions', 'evidence': 'RAW-EVIDENCE-MUST-NOT-BE-RESENT',
            'figures': ['figure.png'], 'facts': {'fixture': 7},
            'citations': {'Fixture': 'https://example.test/source'},
        }

    def test_repair_packet_is_compact_and_evidence_complete(self):
        finding = {'passed': False, 'errors': ['수치 오류', '수치 오류'], 'warnings': ['용어']}
        with patch.object(r.checks, 'evidence_tables', return_value=[['표', ['값'], [[7]]]]):
            request = r.repair_request(self.bundle, '{"draft":1}', finding, 2)
        self.assertEqual((request['model'], request['reasoning_effort']), (r.MODEL, 'max'))
        self.assertEqual([message['role'] for message in request['messages']], ['system', 'user'])
        payload = request['messages'][1]['content']
        self.assertIn('"prior_draft":"{\\"draft\\":1}"', payload)
        self.assertIn('verified_facts', payload)
        self.assertIn('https://example.test/source', payload)
        self.assertNotIn('RAW-EVIDENCE-MUST-NOT-BE-RESENT', payload)
        self.assertEqual(payload.count('수치 오류'), 1)

    def test_initial_incomplete_response_is_archived_and_retried(self):
        good = json.dumps({'fixture': 2})
        responses = [answer('{"fixture":', finish='length', response_id='cut'),
                     answer(good, response_id='fixed')]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(r.urllib.request, 'urlopen', side_effect=responses), \
                patch.object(r, 'validate_submission'), \
                patch.object(r.checks, 'evidence_tables', return_value=[]), \
                patch.object(r.checks, 'audit', return_value={'passed': True, 'errors': [], 'warnings': []}):
            run = Path(folder)
            request, result, data = r.validated_response(self.bundle, 'key', run)
            self.assertEqual((result['id'], data), ('fixed', {'fixture': 2}))
            self.assertEqual(request['messages'][1], r.build_request(self.bundle)['messages'][1])
            self.assertEqual(request['reasoning_effort'], 'max')
            history = json.loads((run / 'attempt_history.json').read_bytes())
            self.assertEqual([x['outcome'] for x in history], ['incomplete', 'passed'])
            self.assertTrue(all(x['requested_model'] == r.MODEL for x in history))
            for index, entry in enumerate(history, 1):
                for filename in entry['hashes']:
                    self.assertEqual(r.digest(run/'attempts'/str(index)/filename),
                                     entry['hashes'][filename])

    def test_incomplete_repair_keeps_last_complete_draft(self):
        first = json.dumps({'fixture': 1})
        final = json.dumps({'fixture': 3})
        responses = [answer(first, response_id='rejected'),
                     answer('{"fixture":', finish='length', response_id='cut'),
                     answer(final, response_id='fixed')]
        audits = [{'passed': False, 'errors': ['수치 오류'], 'warnings': []},
                  {'passed': True, 'errors': [], 'warnings': []}]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(r.urllib.request, 'urlopen', side_effect=responses), \
                patch.object(r, 'validate_submission'), \
                patch.object(r.checks, 'evidence_tables', return_value=[]), \
                patch.object(r.checks, 'audit', side_effect=audits):
            run = Path(folder)
            _, result, data = r.validated_response(self.bundle, 'key', run)
            self.assertEqual((result['id'], data), ('fixed', {'fixture': 3}))
            for attempt in (2, 3):
                request = json.loads((run/'attempts'/str(attempt)/'request.json').read_bytes())
                repair = json.loads(request['messages'][1]['content'].split('\n', 1)[1])
                self.assertEqual(repair['prior_draft'], first)
            history = json.loads((run/'attempt_history.json').read_bytes())
            self.assertEqual([x['outcome'] for x in history], ['rejected', 'incomplete', 'passed'])

    def test_payment_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            marker = run / 'api_started'
            def offline(*args, **kwargs):
                self.assertTrue(marker.is_file())
                raise urllib.error.URLError('offline')
            with patch.dict(r.os.environ, {'DHODH_API_START_MARKER': str(marker)}), \
                    patch.object(r.checks, 'instructions', return_value='fixture'), \
                    patch.object(r.urllib.request, 'urlopen', side_effect=offline) as post:
                with self.assertRaisesRegex(ValueError, 'policy'):
                    r.validated_response(dict(self.bundle, solar_policy='missing policy'), 'fixture', run)
                self.assertFalse(marker.exists())
                post.assert_not_called()
                with self.assertRaisesRegex(ValueError, 'validation failed'):
                    r.validated_response(self.bundle, 'fixture', run)
                self.assertEqual(post.call_count, 2)

    def test_transport_error_retries_initial_request(self):
        good = json.dumps({'fixture': 3})
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(r.urllib.request, 'urlopen', side_effect=[
                    urllib.error.URLError('temporary'), answer(good)]), \
                patch.object(r, 'validate_submission'), \
                patch.object(r.checks, 'instructions', return_value='fixture'), \
                patch.object(r.checks, 'audit', return_value={'passed': True, 'errors': [], 'warnings': []}):
            run = Path(folder)
            request, _, data = r.validated_response(self.bundle, 'key', run)
            self.assertEqual(data, {'fixture': 3})
            self.assertEqual(request['messages'][1], r.build_request(self.bundle)['messages'][1])
            self.assertEqual(request['reasoning_effort'], 'max')
            self.assertEqual(request, r.build_request(self.bundle))
            history = json.loads((run/'attempt_history.json').read_bytes())
            self.assertEqual([x['outcome'] for x in history], ['transport_error', 'passed'])
            self.assertNotIn('response.json', history[0]['hashes'])

    def test_semantic_gate_runs_after_deterministic_checks(self):
        bundle = {**self.bundle, 'facts': {'science_contract': {'fixture': True}}}
        gate = Mock()
        gate.review.return_value = {'passed': True, 'errors': [], 'warnings': []}
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(r.urllib.request, 'urlopen', return_value=answer(json.dumps({'fixture': 4}))), \
                patch.object(r, 'validate_submission'), \
                patch.object(r.checks, 'instructions', return_value='fixture'), \
                patch.object(r.checks, 'audit', return_value={'passed': True, 'errors': [], 'warnings': []}), \
                patch.object(r, '_module', return_value=gate):
            run = Path(folder)
            r.validated_response(bundle, 'key', run)
            gate.review.assert_called_once()
            self.assertTrue(json.loads((run/'submission_checks.json').read_bytes())['passed'])

    def test_malformed_semantic_verdict_never_publishes(self):
        bundle = {**self.bundle, 'facts': {'science_contract': {'fixture': True}}}
        gate = Mock()
        gate.review.return_value = {}
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(r, 'SOLAR_MAX_ATTEMPTS', 1), \
                patch.object(r.urllib.request, 'urlopen', return_value=answer(json.dumps({'fixture': 5}))), \
                patch.object(r, 'validate_submission'), \
                patch.object(r.checks, 'instructions', return_value='fixture'), \
                patch.object(r.checks, 'audit', return_value={'passed': True, 'errors': [], 'warnings': []}), \
                patch.object(r, '_module', return_value=gate):
            run = Path(folder)
            with self.assertRaises(ValueError):
                r.validated_response(bundle, 'key', run)
            history = json.loads((run/'attempt_history.json').read_bytes())
            self.assertEqual(history[-1]['outcome'], 'invalid_semantic_verdict')
            self.assertFalse(history[-1]['passed'])


if __name__ == '__main__':
    unittest.main()
