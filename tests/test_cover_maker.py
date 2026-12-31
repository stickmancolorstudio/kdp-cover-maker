"""Tests for kdp_cover_maker. Run: python3 -m unittest discover -s tests -v"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from kdp_cover_maker import (  # noqa: E402
    BLEED_IN, DPI, cover_dimensions, parse_trim, render_cover, render_guides,
)


class TestDimensions(unittest.TestCase):
    def test_known_kdp_example(self):
        # 8.5x11, 60 pages, white paper:
        # spine = 60 * 0.002252 = 0.1351 in
        # width = 0.125 + 8.5 + 0.1351 + 8.5 + 0.125 = 17.3851 in
        # height = 0.125 + 11 + 0.125 = 11.25 in
        dims = cover_dimensions(8.5, 11.0, 60, "white")
        self.assertAlmostEqual(dims["spine_in"], 0.1351, places=4)
        self.assertAlmostEqual(dims["full_cover_in"][0], 17.3851, places=4)
        self.assertAlmostEqual(dims["full_cover_in"][1], 11.25, places=4)
        self.assertEqual(dims["full_cover_px_300dpi"],
                         [round(17.3851 * DPI), 3375])

    def test_cream_paper_spine_is_thicker(self):
        white = cover_dimensions(6, 9, 200, "white")
        cream = cover_dimensions(6, 9, 200, "cream")
        self.assertGreater(cream["spine_in"], white["spine_in"])
        self.assertAlmostEqual(cream["spine_in"], 0.5, places=4)

    def test_panels_are_contiguous(self):
        dims = cover_dimensions(8, 10, 120, "color")
        back, spine, front = (dims["panels_in"][k]
                              for k in ("back", "spine", "front"))
        self.assertEqual(back[0], BLEED_IN)
        self.assertAlmostEqual(back[1], spine[0], places=4)
        self.assertAlmostEqual(spine[1], front[0], places=4)
        self.assertAlmostEqual(front[1] + BLEED_IN,
                               dims["full_cover_in"][0], places=4)

    def test_thin_spine_warns_and_blocks_spine_text(self):
        dims = cover_dimensions(8.5, 11, 60, "white")
        self.assertFalse(dims["spine_text_ok"])
        self.assertTrue(any("spine" in w.lower() for w in dims["warnings"]))

    def test_thick_book_allows_spine_text(self):
        dims = cover_dimensions(6, 9, 300, "white")
        self.assertTrue(dims["spine_text_ok"])

    def test_rejects_too_few_pages_and_bad_paper(self):
        with self.assertRaises(ValueError):
            cover_dimensions(8.5, 11, 10, "white")
        with self.assertRaises(ValueError):
            cover_dimensions(8.5, 11, 60, "glossy")

    def test_parse_trim(self):
        self.assertEqual(parse_trim("8.5x11"), (8.5, 11.0))
        self.assertEqual(parse_trim(" 6 x 9 "), (6.0, 9.0))
        self.assertEqual(parse_trim("7.5x9.25"), (7.5, 9.25))
        with self.assertRaises(ValueError):
            parse_trim("huge")


class TestRender(unittest.TestCase):
    def test_render_exact_pixel_size_and_barcode_box(self):
        cover, dims = render_cover(
            title="Fun Vehicles", subtitle="A Coloring Book for Kids",
            author="Stickman Color Studio", badge="50+ Fun Pages",
            blurb="Big bold vehicles to colour.",
            bullets=["Single-sided pages"],
            trim_w=8.5, trim_h=11.0, pages=60, paper="white")
        self.assertEqual(list(cover.size), dims["full_cover_px_300dpi"])
        # Barcode keep-out box: bottom-right of the BACK cover must be white.
        back_x1 = round(dims["panels_in"]["back"][1] * DPI)
        probe_x = back_x1 - round(0.35 * DPI)
        probe_y = cover.height - round((BLEED_IN + 0.35) * DPI)
        self.assertEqual(cover.getpixel((probe_x, probe_y)), (255, 255, 255))

    def test_render_with_front_art_and_guides(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            art_path = os.path.join(tmp, "art.png")
            Image.new("RGB", (800, 600), (30, 144, 255)).save(art_path)
            cover, dims = render_cover(
                title="Cute Dinosaurs", author="Stickman Color Studio",
                trim_w=8.5, trim_h=11.0, pages=200, paper="white",
                theme="forest", front_art=art_path)
            self.assertEqual(list(cover.size), dims["full_cover_px_300dpi"])
            guides = render_guides(cover, dims)
            self.assertEqual(guides.size, cover.size)
            # Guide overlay must actually change pixels (trim/spine lines).
            self.assertNotEqual(guides.getpixel((5, 5)),
                                cover.getpixel((5, 5)))

    def test_all_themes_render(self):
        for theme in ("sunny", "ocean", "forest", "grape", "paper"):
            cover, _ = render_cover(title="Test Book", author="A. Uthor",
                                    trim_w=6, trim_h=9, pages=100,
                                    theme=theme)
            self.assertGreater(cover.width, cover.height)


if __name__ == "__main__":
    unittest.main()
