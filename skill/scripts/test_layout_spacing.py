"""Offline tests for page-density classification. No DOCX is generated or changed."""

from pathlib import Path
import importlib.util
import tempfile
import unittest

from PIL import Image, ImageDraw


SPEC = importlib.util.spec_from_file_location(
    "review_layout", Path(__file__).with_name("review_layout.py"))
review_layout = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review_layout)


class LayoutSpacingTests(unittest.TestCase):
    def test_bottom_whitespace_measurement_detects_sparse_page(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "page.png"
            image = Image.new("RGB", (1000, 1414), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((120, 100, 880, 480), fill="black")
            image.save(path)
            self.assertGreater(review_layout.bottom_whitespace_ratio(path), 0.45)

    def test_severe_intermediate_gap_is_failure_and_last_page_is_warning(self):
        pages = [
            {"number": 1, "bottom_whitespace_ratio": 0.65},
            {"number": 2, "bottom_whitespace_ratio": 0.66},
        ]
        failures, warnings = review_layout.page_spacing_findings(pages, None)
        self.assertTrue(any("1쪽" in item and "해소" in item for item in failures))
        self.assertFalse(any("2쪽" in item for item in failures))
        self.assertTrue(any("2쪽" in item and "11pt" in item for item in warnings))

    def test_reference_page_should_use_prior_page_space(self):
        pages = [
            {"number": 1, "bottom_whitespace_ratio": 0.08},
            {"number": 2, "bottom_whitespace_ratio": 0.27},
            {"number": 3, "bottom_whitespace_ratio": 0.18},
        ]
        failures, warnings = review_layout.page_spacing_findings(pages, 3)
        self.assertFalse(failures)
        self.assertTrue(any("참고문헌" in item and "2쪽" in item for item in warnings))

    def test_dense_pages_need_no_spacing_action(self):
        pages = [
            {"number": 1, "bottom_whitespace_ratio": 0.12},
            {"number": 2, "bottom_whitespace_ratio": 0.19},
        ]
        self.assertEqual(review_layout.page_spacing_findings(pages, 2), ([], []))


if __name__ == "__main__":
    unittest.main()
