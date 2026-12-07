import os
import tempfile
import unittest

from PIL import Image

import hook_frame


class HookFrameTests(unittest.TestCase):
    def test_frame_is_full_vertical_and_blank_where_text_and_captions_go(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "hook.png")
            hook_frame.render_hook_png("clean pipe", "clogged pipe", out)
            with Image.open(out) as img:
                self.assertEqual(img.size, (1080, 1920))
                rgb = img.convert("RGB")
                # The hook line is burned in at the top and captions at the
                # bottom, so both bands stay paper white.
                self.assertEqual(rgb.getpixel((540, 300)), (255, 255, 255))
                self.assertEqual(rgb.getpixel((540, 1750)), (255, 255, 255))

    def test_each_phrase_picks_its_own_primitive(self):
        self.assertIs(hook_frame.primitive_for("clean pipe"), hook_frame._pipe)
        self.assertIs(hook_frame.primitive_for("dead battery"), hook_frame._battery)
        self.assertIs(hook_frame.primitive_for("wet sponge"), hook_frame._sponge)

    def test_unknown_phrase_still_draws_something(self):
        self.assertIs(hook_frame.primitive_for("a quiet street"), hook_frame._generic)

    def test_frame_uses_both_phrases_and_the_accent_colour(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "hook.png")
            hook_frame.render_hook_png("clean pipe", "clogged pipe", out)
            with Image.open(out) as img:
                rgb = img.convert("RGB")
                colours = {rgb.getpixel((x, y)) for x in range(0, 1080, 6) for y in range(0, 1920, 6)}
            self.assertIn(hook_frame.ACCENT, colours)
            self.assertIn(hook_frame.INK, colours)


if __name__ == "__main__":
    unittest.main()
