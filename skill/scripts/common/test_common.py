"""Offline behavior checks; synthetic figures are not course evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from build_instructions import build_bundle, PROFILES
from plot_style import export_figure, report_style, select_report_font

SKILLS = Path(__file__).resolve().parents[2]


class InheritanceTests(unittest.TestCase):
    def test_each_course_receives_shared_rules_and_only_its_profile(self):
        for course, (profile, _) in PROFILES.items():
            with self.subTest(course=course):
                result = build_bundle(course)
                self.assertIn('references/common/scientific-writing.md', result['instruction_files'])
                self.assertIn('references/common/visualization.md', result['instruction_files'])
                foreign = {name for name, _ in PROFILES.values()} - {profile}
                self.assertFalse(any(path.startswith(tuple(foreign)) for path in result['instruction_files']))
                for path, digest in result['hashes'].items():
                    self.assertEqual(hashlib.sha256((SKILLS / path).read_bytes()).hexdigest(), digest)

    def test_shared_change_is_inherited_without_copying_course_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copy2(SKILLS/'SKILL.md',root/'SKILL.md')
            for name in ['references','scripts','assets']:
                shutil.copytree(SKILLS / name, root / name, ignore=shutil.ignore_patterns('__pycache__'))
            before = {course: build_bundle(course, skills_root=root) for course in PROFILES}
            shared = root / 'references/common/scientific-writing.md'
            shared.write_text(shared.read_text(encoding='utf-8') + '\nSYNTHETIC INHERITANCE MARKER\n', encoding='utf-8')
            for course in PROFILES:
                after = build_bundle(course, skills_root=root)
                self.assertIn('SYNTHETIC INHERITANCE MARKER', after['instructions'])
                key = 'references/common/scientific-writing.md'
                self.assertNotEqual(before[course]['hashes'][key], after['hashes'][key])

    def test_foreign_profiles_rejected(self):
        with self.assertRaises(ValueError):
            build_bundle('data-mining')
        with self.assertRaises(ValueError):
            build_bundle('deep-learning', include_fentanyl=True)

    def test_output_language_override_is_explicit_and_scoped(self):
        result = build_bundle('deep-learning', output_language='English')
        self.assertEqual(result['output_language'], 'English')
        self.assertIn('complete report must be written in clear academic English', result['instructions'])
        self.assertIsNone(build_bundle('deep-learning')['output_language'])
        with self.assertRaisesRegex(ValueError, 'Unsupported output language'):
            build_bundle('deep-learning', output_language='French')


class FigureTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.source = self.root / 'synthetic.csv'
        self.source.write_text('x,y\n0,1\n1,\n2,3\n', encoding='utf-8')
        self.fig, self.ax = plt.subplots(figsize=(6, 3), layout='constrained')
        self.ax.plot([0, 1, 2], [1, np.nan, 3], marker='o')
        self.ax.set_title('Synthetic observations across indices')
        self.meta = {'figure_id': 'SYNTHETIC', 'purpose': 'offline export test only',
                     'units': {'x': 'index', 'y': 'arbitrary'}, 'n': 3,
                     'transformations': [], 'missing_data': 'NaN retained as a gap',
                     'uncertainty': None, 'seed': None, 'font': 'DejaVu Sans'}

    def tearDown(self):
        plt.close(self.fig)
        self.folder.cleanup()

    def test_style_is_scoped_and_does_not_change_data(self):
        before = matplotlib.rcParams['axes.prop_cycle']
        values = self.ax.lines[0].get_ydata().copy()
        with report_style(require_korean=False) as font:
            self.assertTrue(font)
            self.ax.set(xlabel='Index', ylabel='Value (arbitrary)')
        self.assertEqual(matplotlib.rcParams['axes.prop_cycle'], before)
        np.testing.assert_equal(values, self.ax.lines[0].get_ydata())

    def test_font_selection_uses_installed_korean_fallback(self):
        from matplotlib import font_manager
        with patch.object(font_manager.fontManager, 'ttflist', [SimpleNamespace(name='Malgun Gothic')]):
            self.assertEqual(select_report_font(), 'Malgun Gothic')
        with patch.object(font_manager.fontManager, 'ttflist', []):
            with self.assertRaises(RuntimeError):
                select_report_font()

    def test_exports_real_files_and_source_hashes_without_overwrite(self):
        stem = self.root / 'figure'
        data = export_figure(self.fig, stem, sources=[self.source], provenance=self.meta,
                             formats=('png', 'pdf', 'svg'))
        self.assertEqual(len(data['outputs']), 3)
        self.assertEqual(data['sources'][0]['sha256'], hashlib.sha256(self.source.read_bytes()).hexdigest())
        for output in data['outputs']:
            path = Path(output['path'])
            self.assertGreater(path.stat().st_size, 0)
            self.assertEqual(output['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.root / 'figure.figure.json').read_text(encoding='utf-8'))['visual_review'], 'pending')
        with self.assertRaises(FileExistsError):
            export_figure(self.fig, stem, sources=[self.source], provenance=self.meta)

    def test_untitled_figure_is_rejected(self):
        self.ax.set_title('')
        with self.assertRaises(ValueError):
            export_figure(self.fig, self.root / 'untitled', sources=[self.source], provenance=self.meta)
        self.assertFalse((self.root / 'untitled.png').exists())

    def test_missing_provenance_is_rejected_before_export(self):
        with self.assertRaises(ValueError):
            export_figure(self.fig, self.root / 'invalid', sources=[self.source], provenance={})
        self.assertFalse((self.root / 'invalid.png').exists())


if __name__ == '__main__':
    unittest.main()
