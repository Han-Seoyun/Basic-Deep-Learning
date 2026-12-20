import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import run_submission as app
import workspace_space as space


class Reservation(unittest.TestCase):
    def test_delivered_manuscript_check_is_separate_from_patch_failure(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app,'ROOT',Path(folder)):
            archive = app.ROOT/'experiment/report_audit/fixture'
            run = archive/'runs/test'
            app.save(run/'checkpoint.json',dict(attempt=1,sha256='saved',partial=False))
            app.save(run/'attempts/1/deterministic_checks.json',dict(errors=['A','B'],warnings=[]))
            app.save(archive/'last_feedback.json',dict(attempt=3,stage='patch_length',errors=['limit']))
            app.record_delivery(archive,status='pending',sha256='saved')
            result = app.read(archive/'delivery.json')
            self.assertEqual(result['manuscript_checks']['error_count'],2)
            self.assertEqual(result['manuscript_checks']['attempt'],1)
            self.assertEqual(result['last_request'],dict(attempt=3,stage='patch_length'))
            self.assertFalse(result['approved'])

    def test_duplicate_and_explicit_new_request(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            first=app.reserve(root,'fixture')
            with self.assertRaises(SystemExit):
                app.reserve(root,'fixture',True)
            app.save(first/'delivery.json',dict(status='pending'))
            with self.assertRaises(SystemExit):
                app.reserve(root,'fixture')
            self.assertNotEqual(first,app.reserve(root,'fixture',True))

    def test_status_and_measurement_consistency(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'orchestration/a/state.json'
            app.save(path,dict(status='ready_for_solar'))
            for status in ('pending','approved','no_complete_docx'):
                app.record_delivery(root,status=status,approved=status=='approved')
                self.assertEqual(app.read(path)['status'],status)
                self.assertFalse(app.read(root/'delivery.json')['visual_review_completed'])
            with self.assertRaises(ValueError):
                app.record_delivery(root,status='pending',approved=True)
            with self.assertRaises(ValueError):
                app.record_delivery(root,status='approved')
        valid=dict(failures=[],pages=[dict(bottom_whitespace_ratio=.85),{}],page_count=20)
        self.assertLess(app.quality(valid),app.quality(dict(valid,page_count=21,pages=[])))

    def test_entrypoint_releases_only_before_dispatch(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(app,'ROOT',Path(folder)), \
                patch.object(app.sys,'argv',['test','--generate']), \
                patch.dict(app.os.environ,{'UPSTAGE_API_KEY':'offline'}), \
                patch('skill_integrity.check_skill'), \
                patch.object(app.subprocess,'run',side_effect=AssertionError('no external process')):
            app.save(app.ROOT/'experiment/reproduction.json',{})
            app.save(app.ROOT/'skill/assets/solar-profile.json',{})
            audit=app.ROOT/'experiment/report_audit'
            with patch.object(app,'choose_temp_parent',side_effect=OSError('disk full')):
                with self.assertRaisesRegex(OSError,'disk full'):
                    app.main()
            with patch.object(app,'choose_temp_parent',return_value=Path(folder).parent), \
                    patch.object(app.shutil,'copytree',side_effect=OSError('copy failed')):
                with self.assertRaisesRegex(OSError,'copy failed'):
                    app.main()
            records=[app.read(path) for path in audit.glob('*/delivery.json')]
            self.assertEqual(len(records),2)
            self.assertTrue(all(r['retryable_before_paid'] and r['status']=='no_complete_docx'
                                for r in records))

    def test_prior_delivery_survives_failed_replace_and_invalid_state(self):
        with tempfile.TemporaryDirectory() as folder:
            archive=Path(folder)
            app.save(archive/'orchestration/a/state.json',[])
            app.record_delivery(archive,status='pending')
            path=archive/'delivery.json'
            previous=app.read(path)
            self.assertTrue(previous['state_update_errors'])
            with patch.object(app.os,'replace',side_effect=OSError('write failed')):
                with self.assertRaises(OSError):
                    app.save(path,{'invalid':True})
            self.assertEqual(app.read(path),previous)

    def test_rendered_order(self):
        from review_layout import caption_order_failures
        rows = [dict(kind='table',text='표 1.'),dict(kind='figure',text='그림 1.')]
        self.assertFalse(caption_order_failures(rows))
        rows.extend([dict(kind='table',text='표 3.'),dict(kind='table',text='표 2.')])
        self.assertEqual(len(caption_order_failures(rows)),2)

    def test_workspace_falls_back_to_project_drive_and_sets_all_temp_variables(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'project'; root.mkdir()
            system=Path(folder)/'small'; system.mkdir()
            with patch.object(space.tempfile,'gettempdir',return_value=str(system)), \
                    patch.object(space.shutil,'disk_usage',side_effect=lambda p:
                        type('U',(),{'free': 10 if Path(p)==system else space.MIN_HEADROOM+1_000})()):
                chosen=space.choose_temp_parent(root,100)
            self.assertEqual(chosen,root.parent.resolve())
            env=space.isolated_environment({'KEEP':'yes'},chosen)
            self.assertEqual({env[k] for k in ('TMP','TEMP','TMPDIR')},{str(chosen)})
            self.assertEqual(env['KEEP'],'yes')

    def test_source_size_ignores_audit_and_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'skill').mkdir(); (root/'experiment/report_audit').mkdir(parents=True)
            (root/'skill/kept.py').write_bytes(b'123')
            (root/'skill/ignored.pyc').write_bytes(b'x'*100)
            (root/'experiment/report_audit/ignored.json').write_bytes(b'x'*100)
            self.assertEqual(space.source_size(root),3)

    def test_prepaid_failure_can_retry_but_paid_run_stays_reserved(self):
        with tempfile.TemporaryDirectory() as folder:
            audit=Path(folder)
            first=app.reserve(audit,'fixture')
            app.record_delivery(first,status='no_complete_docx',reason='copy failed',
                                retryable_before_paid=True)
            second=app.reserve(audit,'fixture')
            app.record_delivery(second,status='no_complete_docx',reason='provider failed',
                                retryable_before_paid=False)
            with self.assertRaises(SystemExit):
                app.reserve(audit,'fixture')

    def test_audit_copy_failure_is_recorded_without_hiding_delivery(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); archive=root/'audit'; archive.mkdir()
            report=root/'report'; (report/'runs').mkdir(parents=True)
            (report/'runs/x.txt').write_text('x')
            with patch.object(app.shutil,'copytree',side_effect=OSError('locked')):
                errors=app.preserve_audit(report,archive)
            self.assertTrue(errors)
            app.record_delivery(archive,status='no_complete_docx',reason='fixture',audit_copy_errors=errors)
            self.assertTrue((archive/'delivery.json').is_file())

    def test_space_preflight_failure_is_retryable_and_pending_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            audit=Path(folder); first=app.reserve(audit,'fixture')
            marker=first/'api_started'; pending=Path(folder)/'pending.docx'
            app.record_unhandled_failure(first,pending,OSError('no space'),marker,[])
            self.assertTrue(app.read(first/'delivery.json')['retryable_before_paid'])
            app.reserve(audit,'fixture')
        with tempfile.TemporaryDirectory() as folder:
            archive=Path(folder)/'audit'; archive.mkdir(); pending=Path(folder)/'pending.docx'
            pending.write_bytes(b'complete draft')
            app.record_unhandled_failure(archive,pending,OSError('copy failed'),archive/'api_started',[])
            record=app.read(archive/'delivery.json')
            self.assertEqual(record['status'],'pending')
            self.assertFalse(record['retryable_before_paid'])

    def test_published_candidate_survives_terminal_record_failure(self):
        with tempfile.TemporaryDirectory(dir='D:/') as folder:
            archive=Path(folder)/'audit'; archive.mkdir()
            pending=Path(folder)/'missing-pending.docx'
            published=Path(folder)/'12_fixture_DHODH_Virtual_Screening.docx'
            published.write_bytes(b'complete measured Solar manuscript')
            app.record_unhandled_failure(archive,pending,OSError('delivery record failed'),
                                         archive/'api_started',[],published)
            record=app.read(archive/'delivery.json')
            self.assertEqual(record['status'],'pending')
            self.assertFalse(record['approved'])
            self.assertEqual(record['file'],published.name)
            self.assertEqual(record['sha256'],app.digest(published))
            self.assertEqual(record['preserved_stage'],'published_before_terminal_record')

    def test_pending_checkpoint_is_preferred_until_a_published_candidate_exists(self):
        with tempfile.TemporaryDirectory(dir='D:/') as folder:
            archive=Path(folder)/'audit'; archive.mkdir()
            pending=Path(folder)/'pending.docx'; pending.write_bytes(b'best checkpoint')
            missing=Path(folder)/'missing.docx'
            app.record_unhandled_failure(archive,pending,RuntimeError('final verifier unavailable'),
                                         archive/'api_started',[],missing)
            record=app.read(archive/'delivery.json')
            self.assertEqual(record['status'],'pending')
            self.assertEqual(record['file'],pending.name)
            self.assertNotIn('preserved_stage',record)

    def test_final_verifier_transport_failure_does_not_spend_a_retry(self):
        with tempfile.TemporaryDirectory(dir='D:/') as folder, \
                patch.dict(app.os.environ,{'UPSTAGE_API_KEY':'offline'}):
            run=Path(folder); doc=run/'measured.docx'; doc.write_bytes(b'measured Solar manuscript')
            app.save(run/'page_review.json',dict(docx_sha256=app.digest(doc),failures=[],
                page_count=1,pages=[dict(number=1,bottom_whitespace_ratio=.1)]))
            app.save(run/'layout_validation.json',dict(docx_sha256=app.digest(doc)))
            app.save(run/'attempt_history.json',[dict(attempt=1,passed=True,effort='max',
                response_model='solar-mini-4-5-261203',requested_model='solar-mini-4-5-261203',hashes={})])
            app.save(run/'document.json',{})
            app.save(run/'bundle.json',{})
            (run/'attempts/1').mkdir(parents=True)
            from deep import semantic_gate
            request={'model':'solar-mini-4-5-261203','messages':[]}
            with patch.object(semantic_gate,'verify_archive'), \
                    patch.object(semantic_gate,'request_for',return_value=request), \
                    patch('urllib.request.urlopen',side_effect=TimeoutError('offline')) as api:
                with self.assertRaisesRegex(ValueError,'Incomplete Solar final verdict'):
                    app.final_approval(run,doc)
            self.assertEqual(api.call_count,1)
            self.assertFalse((run/'verdict_retry.json').exists())

    def test_delivery_survives_corrupt_state(self):
        with tempfile.TemporaryDirectory() as folder:
            archive=Path(folder); state=archive/'orchestration/a/state.json'
            state.parent.mkdir(parents=True); state.write_text('{broken')
            app.record_delivery(archive,status='no_complete_docx',reason='fixture')
            record=app.read(archive/'delivery.json')
            self.assertEqual(record['status'],'no_complete_docx')
            self.assertTrue(record['state_update_errors'])
