"""Temporary document fragments only. No model call or project output."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from docx.shared import Cm
from PIL import Image

import review_layout as review


class PortableReview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        patched = patch.object(review, 'ROOT', root)
        patched.start()
        self.addCleanup(patched.stop)
        self.run_dir = root / 'report/runs/test'
        self.run_dir.mkdir(parents=True)
        self.target = root / 'report/fixture.docx'
        doc = Document()
        doc.add_heading('Fixture', 0)
        doc.add_paragraph('Test paragraph')
        image = root / 'image.png'
        Image.new("RGB", (100, 30), 'blue').save(image)
        doc.add_picture(str(image), width=Cm(10))
        doc.add_paragraph('Figure 1. Test', 'Caption').alignment = 1
        doc.add_paragraph('Interpretation')
        table = doc.add_table(rows=3, cols=2)
        for i, row in enumerate(table.rows):
            for j, cell in enumerate(row.cells):
                cell.text = f'Item {i}-{j}'
        doc.add_paragraph('Table 1. Test', 'Caption').alignment = 1
        doc.add_heading('References', level=1)
        doc.add_paragraph('Test')
        doc.save(self.target)
        (self.run_dir / 'layout_validation.json').write_text(json.dumps(dict(
            docx_path='report/fixture.docx', docx_sha256=review.sha256(self.target))), encoding='utf8')

    def test_failure_is_never_approval(self):
        with patch.object(review, '_word_render', side_effect=ImportError), \
                patch.object(review, '_portable_render', side_effect=RuntimeError('no tools')):
            with self.assertRaisesRegex(ValueError, 'LibreOffice'):
                review.render(self.run_dir)
        self.assertFalse((self.run_dir / 'page_review.json').exists())
        blocked = json.loads((self.run_dir / 'layout_blocked.json').read_bytes())
        self.assertIn('no tools', blocked['reason'])
        self.assertFalse(blocked['visual_review_completed'])

    def test_measured_failure_cannot_trigger_a_different_renderer(self):
        def failed(target, folder):
            Image.new('RGB', (70, 90), 'white').save(folder / 'page_001.png')
            return 1, [], ['invalid placement'], None
        with patch.object(review, '_word_render', side_effect=failed), \
                patch.object(review, '_portable_render') as portable:
            result = review.render(self.run_dir)
        portable.assert_not_called()
        self.assertEqual(result['failures'], ['invalid placement'])
        self.assertEqual(result['renderer'], 'word')
        self.assertFalse(result['visual_review_completed'])

    def test_real_portable_export_if_installed(self):
        try:
            review._office_programs()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with patch.object(review, '_word_render', side_effect=ImportError):
            result = review.render(self.run_dir)
        self.assertEqual(result['renderer'], 'libreoffice')
        self.assertEqual(result['review_method'], 'automated_page_measurement')
        self.assertFalse(result['visual_review_completed'])
        self.assertFalse(result['failures'])
        self.assertEqual(result['reference_start_page'], 1)
        self.assertEqual(result['page_count'], 1)
        self.assertEqual(result['placements'][0]['interpretation_page'], 1)
        self.assertEqual(result['placements'][1]['data_row_pages'], [1, 1])
        self.assertEqual(result['docx_sha256'], review.sha256(self.target))
        for row in result['pages']:
            self.assertEqual(row['sha256'], review.sha256(self.run_dir / row['preview']))
