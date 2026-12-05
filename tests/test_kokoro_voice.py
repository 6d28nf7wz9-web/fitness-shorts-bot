"""Offline checks for the Kokoro narration path (no model, no network)."""
import importlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import kokoro_voice


class KokoroChunkingTests(unittest.TestCase):
    def test_short_text_is_one_chunk(self):
        self.assertEqual(kokoro_voice._chunks("Twenty push-ups a day."), ["Twenty push-ups a day."])

    def test_whitespace_is_normalised(self):
        self.assertEqual(kokoro_voice._chunks("  a   b \n c "), ["a b c"])

    def test_long_text_splits_on_sentences_within_limit(self):
        text = " ".join(["Your chest burns around rep fifteen today."] * 20)
        chunks = kokoro_voice._chunks(text)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), kokoro_voice.MAX_CHARS)
            self.assertTrue(chunk.endswith("."))
        self.assertEqual(" ".join(chunks), " ".join(text.split()))


class VoiceEngineSelectionTests(unittest.TestCase):
    def test_kokoro_is_the_default_engine(self):
        os.environ.pop("TTS_ENGINE", None)
        import voice

        self.assertEqual(importlib.reload(voice).ENGINE, "kokoro")

    def test_edge_engine_stays_available_as_a_switch(self):
        os.environ["TTS_ENGINE"] = "edge"
        try:
            import voice

            self.assertEqual(importlib.reload(voice).ENGINE, "edge")
        finally:
            os.environ.pop("TTS_ENGINE", None)
            import voice

            importlib.reload(voice)

    def test_voice_module_imports_without_edge_tts_installed(self):
        import voice

        self.assertTrue(hasattr(voice, "build_audio"))


if __name__ == "__main__":
    unittest.main()
