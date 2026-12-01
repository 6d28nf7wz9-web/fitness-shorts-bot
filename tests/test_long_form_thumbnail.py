import tempfile
import unittest
from pathlib import Path

from PIL import Image

from long_form_thumbnail import (
    HEIGHT,
    WIDTH,
    LongFormThumbnailGenerator,
    ThumbnailError,
    headline_words,
)


class LongFormThumbnailTests(unittest.TestCase):
    def test_headline_is_three_to_five_words_and_contains_key_word(self):
        words = headline_words("What Happens With Daily Push Ups", "Push")
        self.assertGreaterEqual(len(words), 3)
        self.assertLessEqual(len(words), 5)
        self.assertIn("Push", words)

    def test_generates_three_1280_by_720_png_files_from_broll_bank(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root / "pexels_123.mp4"
            video.write_bytes(b"mock-video-file")
            background = Image.new("RGB", (1920, 1080), (110, 125, 140))
            manifest = {
                "sections": [{
                    "section": "Push up technique",
                    "clips": [{
                        "status": "covered",
                        "clip": {
                            "provider": "pexels",
                            "id": "123",
                            "local_path": str(video),
                            "relevance_score": 0.91,
                            "license": {
                                "name": "Pexels License",
                                "url": "https://www.pexels.com/license/",
                            },
                        },
                    }],
                }],
            }
            generator = LongFormThumbnailGenerator(frame_loader=lambda path: background.copy())
            paths = generator.generate(
                "What Happens With Daily Push Ups",
                "Push",
                manifest,
                root / "thumbnails",
            )
            self.assertEqual(len(paths), 3)
            for path in paths:
                self.assertTrue(path.is_file())
                self.assertEqual(path.suffix, ".png")
                with Image.open(path) as image:
                    self.assertEqual(image.size, (WIDTH, HEIGHT))
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual(image.info["B-roll provider"], "pexels")
                    self.assertEqual(image.info["B-roll license"], "https://www.pexels.com/license/")

    def test_rejects_non_licensed_background_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root / "unknown.mp4"
            video.write_bytes(b"mock")
            manifest = {
                "sections": [{
                    "clips": [{
                        "clip": {
                            "provider": "unknown",
                            "id": "1",
                            "local_path": str(video),
                            "license": {"url": "https://example.com/license"},
                        },
                    }],
                }],
            }
            generator = LongFormThumbnailGenerator(frame_loader=lambda path: Image.new("RGB", (8, 8)))
            with self.assertRaises(ThumbnailError):
                generator.generate("Daily Push Ups Explained", "Push", manifest, root / "out")

    def test_requires_a_single_key_word_present_in_title(self):
        with self.assertRaises(ThumbnailError):
            headline_words("Daily Push Up Training", "push ups")
        with self.assertRaises(ThumbnailError):
            headline_words("Daily Push Up Training", "muscle")


if __name__ == "__main__":
    unittest.main()
