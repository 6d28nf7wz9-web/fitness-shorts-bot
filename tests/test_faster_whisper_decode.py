import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from faster_whisper.audio import decode_audio


class FasterWhisperDecodeSmokeTest(unittest.TestCase):
    def test_decode_audio_reads_one_second_pcm_wav(self):
        with tempfile.TemporaryDirectory() as directory:
            wav_path = Path(directory) / "one-second-16khz.wav"
            samples = np.zeros(16_000, dtype=np.int16)
            with wave.open(str(wav_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16_000)
                wav.writeframes(samples.tobytes())
            decoded = decode_audio(str(wav_path), sampling_rate=16_000)
            self.assertEqual(len(decoded), 16_000)


if __name__ == "__main__":
    unittest.main()
