import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import anatomy_render


class AnatomyTests(unittest.TestCase):
    def test_focus_planning_and_unrelated_scene(self):
        loops = anatomy_render.load_library()
        planned = anatomy_render.plan([
            {"narration": "Your lungs expand as you breathe."},
            {"narration": "A person chops vegetables and cooks rice."},
            {"anatomy_focus": "heart", "narration": "The pump moves blood."},
        ], loops)
        self.assertEqual(planned[1]["id"], "lungs_breathing")
        self.assertNotIn(2, planned)
        self.assertEqual(planned[3]["id"], "heart_circulation")

    def test_library_ffmpeg_arguments(self):
        calls = []
        anatomy_render._ffmpeg_loop(
            "anatomy_loops/lungs.mp4", "output/clips/scene_1.mp4", 4.25,
            runner=lambda command, **kwargs: calls.append((command, kwargs)),
        )
        command, kwargs = calls[0]
        self.assertEqual(kwargs, {"check": True})
        self.assertEqual(command[command.index("-stream_loop") + 1], "-1")
        self.assertEqual(command[command.index("-t") + 1], "4.250")
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps=30", command)
        self.assertEqual(command[command.index("-an") + 1], "-c:v")
        self.assertEqual(command[command.index("-crf") + 1], "20")
        self.assertEqual(command[command.index("-pix_fmt") + 1], "yuv420p")

    def test_live_spec_cache_hit_skips_blender(self):
        spec = {"structures": ["heart"], "camera": {"preset": "static"},
                "look": "xray", "seconds": 5}
        payload = json.dumps(spec, sort_keys=True, separators=(",", ":"))
        key = hashlib.sha256(payload.encode()).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                cache = Path("anatomy_cache") / (key + ".mp4")
                cache.parent.mkdir()
                cache.write_bytes(b"cached")
                with patch("anatomy_render.shutil.which", side_effect=AssertionError("Blender should not run")):
                    result = anatomy_render._live({"structures": ["heart"],
                        "camera": {"preset": "static"}, "look": "xray"},
                        {}, 5)
                self.assertEqual(result, cache)
            finally:
                os.chdir(old)

    def test_failed_live_render_falls_back_without_raising(self):
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                Path("anatomy").mkdir()
                Path("anatomy/loops.json").write_text(json.dumps([{
                    "id": "lungs_breathing", "file": "missing.mp4",
                    "focus": ["lungs"], "structures": ["lung_r"],
                    "camera": {"preset": "static", "seconds": 5},
                    "look": "xray", "credit": "CC BY 4.0"}]))
                Path("output").mkdir()
                Path("output/script.json").write_text(json.dumps({
                    "scenes": [{"narration": "Your lungs expand with each breath."}]}))
                Path("output/audio_info.json").write_text(json.dumps([{"seconds": 2}]))
                with patch.dict(os.environ, {"ANATOMY_RENDER_MODE": "live"}), \
                     patch("anatomy_render.shutil.which", return_value="/fake/blender"), \
                     patch("anatomy_render.subprocess.run", side_effect=subprocess.CalledProcessError(1, ["blender"])):
                    self.assertEqual(anatomy_render.run(), [])
                self.assertTrue(Path("output/anatomy_info.json").exists())
            finally:
                os.chdir(old)

    def test_clips_fast_skips_anatomy_and_preserves_scene_order(self):
        import clips_fast
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                Path("output/clips").mkdir(parents=True)
                Path("output").mkdir(exist_ok=True)
                Path("output/script.json").write_text(json.dumps({"scenes": [
                    {"narration": "Lungs expand.", "keyword": "lung anatomy"},
                    {"narration": "A lifter curls a dumbbell.", "keyword": "dumbbell curl"}]}))
                Path("output/audio_info.json").write_text(json.dumps([
                    {"seconds": 2}, {"seconds": 2}]))
                anatomy_file = Path("output/clips/scene_1.mp4")
                anatomy_file.write_bytes(b"anatomy")
                Path("output/anatomy_info.json").write_text(json.dumps([{
                    "scene": 1, "source": "anatomy", "file": str(anatomy_file),
                    "seconds": 2, "clips": [{"source": "anatomy",
                    "keyword": "lungs_breathing", "pixabay_id": "anatomy:lungs_breathing",
                    "seconds": 2}]}]))
                def fake_choose(*args, **kwargs):
                    return ("dumbbell curl", {"id": "stock1", "tags": "dumbbell curl",
                        "pageURL": "https://example.test"}, "https://example.test/video.mp4", True)
                def fake_download(url, path):
                    Path(path).write_bytes(b"raw")
                def fake_process(source, target, seconds, portrait):
                    Path(target).write_bytes(b"processed")
                def fake_concat(parts, output, scene):
                    Path(output).write_bytes(b"stockscene")
                with patch.object(clips_fast, "choose_clip", side_effect=fake_choose) as choose, \
                     patch.object(clips_fast, "download", side_effect=fake_download), \
                     patch.object(clips_fast, "process", side_effect=fake_process), \
                     patch.object(clips_fast, "_concat_parts", side_effect=fake_concat), \
                     patch("clips_fast.try_animate_stock", return_value=None):
                    clips_fast.main()
                self.assertEqual(choose.call_count, 1)
                data = json.loads(Path("output/clips_info.json").read_text())
                self.assertEqual([x["scene"] for x in data], [1, 2])
                self.assertEqual(data[0]["source"], "anatomy")
                self.assertEqual(data[1]["source"], "stock")
            finally:
                os.chdir(old)

    def test_quality_check_accepts_anatomy_sources(self):
        import quality_check
        with tempfile.TemporaryDirectory() as td:
            old = os.getcwd()
            os.chdir(td)
            try:
                Path("output/clips").mkdir(parents=True)
                scenes = []
                clips = []
                for index in range(1, 5):
                    narration = ("Hook words are clear now." if index == 1 else
                                 "Your diaphragm contracts and pulls air into the lungs, where oxygen enters your bloodstream.")
                    scenes.append({"narration": narration})
                    clip = Path(f"output/clips/scene_{index}.mp4")
                    clip.write_bytes(b"visual clip")
                    clips.append({"scene": index, "source": "anatomy" if index <= 2 else "i2v",
                                  "file": str(clip), "clips": []})
                Path("output/script.json").write_text(json.dumps({
                    "title": "How Your Lungs Move Oxygen", "scenes": scenes}))
                Path("output/clips_info.json").write_text(json.dumps(clips))
                with patch("sys.exit", side_effect=AssertionError("quality gate should pass")):
                    quality_check.main()
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main()
