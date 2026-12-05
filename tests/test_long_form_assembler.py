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

    @patch("long_form_assembler._run_checked")
    def test_probe_falls_back_to_positive_stream_duration(self, probe):
        probe.return_value.stdout = '{"format":{"duration":"N/A"},"streams":[{"duration":"nan"},{"duration":"2.5"}]}'
        self.assertEqual(assembler.probe_duration("clip.mp4"), 2.5)
        probe.return_value.stdout = '{"format":{"duration":"N/A"},"streams":[{}]}'
        with self.assertRaisesRegex(assembler.AssemblyError, "clip.mp4"):
            assembler.probe_duration("clip.mp4")

    def test_recorded_voice_is_copied_without_edge_tts(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "my_voice.m4a"
            output = Path(directory) / "narration.m4a"
            source.write_bytes(b"recorded audio")
            result = assembler.resolve_narration({}, "recorded", source, output)
            self.assertEqual(result.read_bytes(), b"recorded audio")

    def test_kokoro_is_the_default_voice_engine(self):
        import inspect

        self.assertEqual(inspect.signature(assembler.assemble).parameters["voice_engine"].default, "kokoro")

    @patch("kokoro_voice.synthesize_mp3")
    def test_kokoro_engine_synthesizes_the_narration(self, synth):
        script = {"sections": [{"narration": "Section one."}]}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "narration.mp3"
            assembler.resolve_narration(script, "kokoro", None, out)
        self.assertEqual(synth.call_args.args[0], "Section one.")
        self.assertIsNone(synth.call_args.kwargs["voice"])

    @patch("kokoro_voice.synthesize_mp3")
    def test_edge_voice_name_falls_back_to_the_kokoro_default(self, synth):
        script = {"sections": [{"narration": "Section one."}]}
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "narration.mp3"
            assembler.resolve_narration(script, "kokoro", None, out, voice="en-US-AndrewNeural")
        self.assertIsNone(synth.call_args.kwargs["voice"])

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
            self.assertEqual(len(segments), 4)  # cut rhythm plus the 13-second assignment boundary
            self.assertEqual(round(sum(s["duration"] for s in segments), 2), 16.0)
            self.assertIsNotNone(segments[0]["path"])
            self.assertIsNone(segments[-1]["path"])
            self.assertEqual(round(segments[2]["duration"], 2), 2.33)

    def test_assignment_boundaries_preserve_adjacent_clips_and_nonzero_source_offset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = root / "first.mp4", root / "second.mp4"
            first.write_bytes(b"first")
            second.write_bytes(b"second")
            manifest = {"sections": [{"section": "test", "clips": [
                {"status": "covered", "start_seconds": 0, "duration_seconds": 8,
                 "clip": {"local_path": str(first)}},
                {"status": "covered", "start_seconds": 8, "duration_seconds": 2,
                 "clip": {"local_path": str(second)}},
            ]}]}
            segments = assembler._manifest_segments(manifest, 10)
            self.assertEqual([round(item["duration"], 2) for item in segments], [5.0, 3.0, 2.0])
            self.assertEqual(segments[1]["path"], first)
            self.assertEqual(segments[1]["source_start"], 5.0)
            self.assertEqual(segments[2]["path"], second)

    def test_offline_ffmpeg_mux_burns_captions_and_honors_nonzero_cut_offset(self):
        import json
        import math
        import shutil
        import struct
        import subprocess
        import wave
        self.assertIsNotNone(shutil.which("ffmpeg"), "FFmpeg is required for this integration fixture")
        self.assertIsNotNone(shutil.which("ffprobe"), "ffprobe is required for this integration fixture")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = root / "first.mp4", root / "second.mp4"
            narration, music = root / "narration.wav", root / "music.wav"
            captions, final = root / "captions.srt", root / "final.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=8",
                            "-vf", "drawbox=x=0:y=0:w=iw:h=ih:color=red:t=fill:enable='gte(t,4)'",
                            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(first)],
                           check=True, capture_output=True)
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=2",
                            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(second)],
                           check=True, capture_output=True)
            manifest = {"sections": [{"section": "adjacent clips", "clips": [
                {"status": "covered", "start_seconds": 0, "duration_seconds": 8,
                 "clip": {"local_path": str(first)}},
                {"status": "covered", "start_seconds": 8, "duration_seconds": 2,
                 "clip": {"local_path": str(second)}},
            ]}]}
            track = assembler.build_video_track(manifest, 10.0, root / "segments")
            # The second cut is at timeline 5s and must seek to source frame 5, not frame zero.
            offset_segment = root / "segments" / "segment_0002.mp4"
            frame = subprocess.run(["ffmpeg", "-v", "error", "-i", str(offset_segment),
                                    "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                                   check=True, capture_output=True).stdout
            center = ((540 * 1920) + 960) * 3
            red, green, blue = frame[center:center + 3]
            self.assertGreater(red, 150, "nonzero source offset should land after the source turns red")
            self.assertLess(green, 80)
            for path, frequency in ((narration, 440), (music, 220)):
                samples = b"".join(struct.pack("<h", int(5000 * math.sin(2 * math.pi * frequency * i / 16000)))
                                   for i in range(160_000))
                with wave.open(str(path), "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16_000)
                    wav.writeframes(samples)
            captions.write_text("1\n00:00:00,200 --> 00:00:09,500\nOffline caption fixture\n", encoding="utf-8")
            assembler.render_final(track, narration, captions, final, music,
                                   "https://example.com/music-license")
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                    "format=duration:stream=width,height,codec_type",
                                    "-of", "json", str(final)], check=True, capture_output=True, text=True)
            data = json.loads(probe.stdout)
            self.assertLessEqual(abs(float(data["format"]["duration"]) - 10.0), 2 / 30)
            video = next(stream for stream in data["streams"] if stream["codec_type"] == "video")
            self.assertEqual((video["width"], video["height"]), (1920, 1080))
            self.assertTrue(any(stream["codec_type"] == "audio" for stream in data["streams"]))

    def test_short_source_is_last_frame_padded_not_replaced_by_slate(self):
        import json
        import shutil
        import subprocess
        self.assertIsNotNone(shutil.which("ffmpeg"), "FFmpeg is required for this integration fixture")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clip = root / "one-second.mp4"
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "color=c=green:s=320x180:r=30:d=1",
                            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                           check=True, capture_output=True)
            manifest = {"sections": [{"section": "short source", "clips": [
                {"status": "covered", "start_seconds": 0, "duration_seconds": 2,
                 "clip": {"local_path": str(clip)}}
            ]}]}
            track = assembler.build_video_track(manifest, 2.0, root / "segments")
            metrics = json.loads((root / "segments" / "video_track_metrics.json").read_text())
            self.assertLessEqual(abs(assembler.probe_duration(track) - 2.0), 2 / 30)
            self.assertGreater(metrics["covered_seconds"], 1.9)
            self.assertEqual(metrics["slate_seconds"], 0.0)

    def test_subprocess_error_surfaces_only_bounded_stderr_tail(self):
        import subprocess
        cause = "x" * 5000
        with patch.object(assembler.subprocess, "run",
                          side_effect=subprocess.CalledProcessError(1, ["ffmpeg"], stderr=cause)):
            with self.assertRaises(assembler.AssemblyError) as raised:
                assembler._run_checked(["ffmpeg", "-version"])
        message = str(raised.exception)
        self.assertIn("stderr tail:", message)
        self.assertLessEqual(len(message), 4100)
        self.assertTrue(message.endswith("x" * 4000))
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
