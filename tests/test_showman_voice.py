import os
import unittest
from unittest.mock import patch

import voice


class ShowmanVoiceTest(unittest.TestCase):
    """Owner's approval, 2026-12-09: the showman speaks in Kokoro am_onyx slowed."""

    def test_showman_slots_use_the_approved_voice(self):
        with patch.dict(os.environ, {"LOOK": "showman"}):
            self.assertEqual(voice.narration_settings(), ("am_onyx", 0.88))

    def test_other_looks_keep_the_channel_narrator(self):
        with patch.dict(os.environ, {"LOOK": "lib_a"}):
            self.assertEqual(voice.narration_settings(), (voice.KOKORO_VOICE, voice.KOKORO_SPEED))

    def test_the_showman_voice_is_not_the_channel_default(self):
        self.assertNotEqual(voice.SHOWMAN_VOICE, voice.KOKORO_VOICE)

    def test_an_explicit_override_still_wins(self):
        with patch.dict(os.environ, {"LOOK": "showman", "SHOWMAN_VOICE": "bm_george", "SHOWMAN_SPEED": "0.8"}):
            import importlib
            importlib.reload(voice)
            self.assertEqual(voice.narration_settings(), ("bm_george", 0.8))
        import importlib
        os.environ.pop("SHOWMAN_VOICE", None)
        os.environ.pop("SHOWMAN_SPEED", None)
        importlib.reload(voice)
