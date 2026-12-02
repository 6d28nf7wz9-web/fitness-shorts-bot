import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import long_form_assembler as assembler
import long_form_private_upload as uploader


class LongFormAssemblerTests(unittest.TestCase):
    def test_narration_text_includes_hook_sections_outro_and_disclaimer(self):
        script = {
            "hook": {"narration": "Hook."},
            "sections": [{"narration": "Section one."}],
            "outro": {"narration": "Subscribe.", "disclaimer": "Educational only."},
        }
        self.assertEqual(
            assembler.narration_text(script),
            "Hook.\n\nSection one.\n\nSubscribe.\n\nEducational only.",
        )

    def test_voice_engine_requires_recording_file(self):
        with self.assertRaises(assembler.AssemblyError):
            assembler.resolve_narration({}, "recorded", None, "unused.mp3")

    def test_recorded_voice_is_copied_without_edge_tts(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "my_voice.m4a"
            output = Path(directory) / "narration.m4a"
            source.write_bytes(b"recorded audio")
            result = assembler.resolve_narration({}, "recorded", source, output)
            self.assertEqual(result.read_bytes(), b"recorded audio")

    def test_music_requires_existing_file_and_https_license(self):
        with tempfile.TemporaryDirectory() as directory:
            music = Path(directory) / "track.mp3"
            music.write_bytes(b"music")
            with self.assertRaises(assembler.AssemblyError):
                assembler.validate_music_license(music, None)
            assembler.validate_music_license(music, "https://www.pexels.com/license/")

    def test_manifest_is_cut_into_six_second_segments_and_gaps_are_slates(self):
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "clip.mp4"
            clip.write_bytes(b"clip")
            manifest = {"sections": [{"section": "hook", "clips": [
                {"status": "covered", "start_seconds": 0, "duration_seconds": 13,
                 "clip": {"local_path": str(clip)}},
                {"status": "uncovered_no_eligible_clip", "start_seconds": 13, "duration_seconds": 3},
            ]}]}
            segments = assembler._manifest_segments(manifest, 16)
            self.assertEqual([round(s["duration"], 1) for s in segments], [5.3, 5.3, 5.3])
            self.assertIsNotNone(segments[0]["path"])
            self.assertIsNone(segments[-1]["path"])
            self.assertTrue(all(4 <= s["duration"] <= 8 for s in segments))

    def test_caption_srt_timestamp_format(self):
        self.assertEqual(assembler._timestamp(65.25), "00:01:05,250")

    def test_render_command_mixes_music_at_low_volume_and_burns_subtitles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("video.mp4", "voice.mp3", "captions.srt", "music.mp3"):
                (root / name).write_bytes(b"x")
            with patch.object(assembler, "probe_duration", return_value=10), \
                 patch.object(assembler.subprocess, "run") as run:
                assembler.render_final(root / "video.mp4", root / "voice.mp3",
                                        root / "captions.srt", root / "final.mp4",
                                        root / "music.mp3", "https://example.com/license")
            command = run.call_args.args[0]
            self.assertIn("subtitles=", " ".join(command))
            self.assertIn("volume=0.080", " ".join(command))
            self.assertIn("amix=inputs=2", " ".join(command))

    def test_video_output_uses_1080p_and_16_9(self):
        self.assertEqual((assembler.WIDTH, assembler.HEIGHT), (1920, 1080))


class PrivateUploadTests(unittest.TestCase):
    def test_privacy_is_hard_coded_private(self):
        class FakeRequest:
            def execute(self):
                return {"id": "video123", "status": {"privacyStatus": "private"}}

        class FakeVideos:
            def insert(self, **kwargs):
                self.kwargs = kwargs
                return FakeRequest()

        class FakeService:
            def __init__(self):
                self.videos_api = FakeVideos()

            def videos(self):
                return self.videos_api

        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "video.mp4"
            video.write_bytes(b"video")
            service = FakeService()
            with patch.object(uploader, "build_youtube_service", return_value=service), \
                 patch("googleapiclient.http.MediaFileUpload", return_value="media"):
                result = uploader.upload_private(video, "Test")
            self.assertEqual(result["privacyStatus"], "private")
            self.assertEqual(service.videos_api.kwargs["body"]["status"]["privacyStatus"], "private")


if __name__ == "__main__":
    unittest.main()
