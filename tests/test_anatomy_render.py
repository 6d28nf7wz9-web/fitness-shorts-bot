import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import anatomy_render as ar


class AnatomyRenderTests(unittest.TestCase):
    def test_focus_planning(self):
        loops = [{"id": "lungs", "focus": ["lungs", "breathing"]}]
        self.assertEqual(ar.plan([{"narration": "The lungs expand during breathing"}], loops)[1]["id"], "lungs")
        self.assertEqual(ar.plan([{"narration": "A banana has potassium"}], loops), {})

    def test_exact_ffmpeg_args(self):
        args = ar._ffmpeg_args("in.mp4", "out.mp4", 4.5)
        self.assertEqual(args, [
            "ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", "in.mp4",
            "-t", "4.5",
            "-vf", "scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "out.mp4"
        ])

    def test_clips_fast_skips_anatomy_and_preserves_scene_order(self):
        import clips_fast
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "output/clips").mkdir(parents=True)
            (root / "output/script.json").write_text(json.dumps({"scenes": [
                {"narration": "The lungs expand during breathing"},
                {"narration": "The heart pumps blood through the body"}
            ]}))
            (root / "output/audio_info.json").write_text(json.dumps([
                {"seconds": 3.0}, {"seconds": 4.0}
            ]))
            entries = [
                {"scene": 1, "source": "anatomy", "file": "output/clips/scene_1.mp4", "seconds": 3,
                 "clips": [{"source": "anatomy", "keyword": "lungs_breathing", "pixabay_id": "anatomy:lungs_breathing"}]},
                {"scene": 2, "source": "anatomy", "file": "output/clips/scene_2.mp4", "seconds": 4,
                 "clips": [{"source": "anatomy", "keyword": "heart_circulation", "pixabay_id": "anatomy:heart_circulation"}]}
            ]
            for i in (1, 2):
                (root / f"output/clips/scene_{i}.mp4").write_bytes(b"fixture")
            (root / "output/anatomy_info.json").write_text(json.dumps(entries))
            old = os.getcwd()
            try:
                os.chdir(root)
                with patch.object(clips_fast, "CLIPS_DIR", "output/clips"), patch.object(clips_fast, "RAW_DIR", "output/raw"):
                    clips_fast.main()
                actual = json.loads((root / "output/clips_info.json").read_text())
            finally:
                os.chdir(old)
            self.assertEqual([x["scene"] for x in actual], [1, 2])
            self.assertTrue(all(x["source"] == "anatomy" for x in actual))

    def test_quality_check_accepts_two_anatomy_scenes(self):
        import quality_check
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "output").mkdir()
            scenes = [
                {"narration": "Why does your body need stronger muscles today"},
                {"narration": "The lungs expand as the diaphragm moves downward slowly with every deep breath"},
                {"narration": "Your heart sends oxygen rich blood toward working muscles during exercise"},
                {"narration": "This simple breathing change can improve your next training session today safely and consistently"}
            ]
            (root / "output/script.json").write_text(json.dumps({"title": "Anatomy", "scenes": scenes}))
            anatomy_file = root / "output/clips/scene_2.mp4"
            anatomy_file.parent.mkdir()
            anatomy_file.write_bytes(b"valid fixture")
            anatomy_file2 = root / "output/clips/scene_3.mp4"
            anatomy_file2.write_bytes(b"valid fixture")
            clips = [
                {"scene": 1, "source": "stock", "clips": [{"tags": "fitness training", "keyword": "fitness training", "pixabay_id": "stock:1"}]},
                {"scene": 2, "source": "anatomy", "file": str(anatomy_file), "clips": [{"pixabay_id": "anatomy:lungs_breathing"}]},
                {"scene": 3, "source": "anatomy", "file": str(anatomy_file2), "clips": [{"pixabay_id": "anatomy:heart_circulation"}]},
                {"scene": 4, "source": "stock", "clips": [{"tags": "fitness training", "keyword": "fitness training", "pixabay_id": "stock:4"}]}
            ]
            (root / "output/clips_info.json").write_text(json.dumps(clips))
            old = os.getcwd()
            try:
                os.chdir(root)
                with patch.object(quality_check, "relevance", return_value=3):
                    quality_check.main()
            finally:
                os.chdir(old)

    def test_failed_live_render_falls_back_to_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "output").mkdir()
            (root / "anatomy_loops").mkdir()
            loopfile = root / "anatomy_loops/lungs.mp4"
            loopfile.write_bytes(b"library-loop")
            (root / "output/script.json").write_text(json.dumps({"scenes": [{"narration": "The lungs expand during breathing"}]}))
            (root / "output/audio_info.json").write_text(json.dumps([{"seconds": 3}]))
            loops = [{"id": "lungs", "file": "anatomy_loops/lungs.mp4", "focus": ["lungs", "breathing"],
                      "structures": ["lung_r"], "camera": {"preset": "orbit", "degrees": 360, "seconds": 5},
                      "look": "xray", "credit": "BodyParts3D CC BY 4.0"}]
            def fake_ffmpeg(args, **kwargs):
                Path(args[-1]).parent.mkdir(parents=True, exist_ok=True)
                Path(args[-1]).write_bytes(b"rendered fixture")
            old = os.getcwd()
            try:
                os.chdir(root)
                with patch.object(ar, "ROOT", root), patch.object(ar, "CLIPS", root / "output/clips"), \
                     patch.object(ar, "INFO", root / "output/anatomy_info.json"), patch.object(ar, "load_loops", return_value=loops), \
                     patch.object(ar, "_render_live", return_value=False), patch("subprocess.run", side_effect=fake_ffmpeg), \
                     patch.dict(os.environ, {"ANATOMY_RENDER_MODE": "live", "ANATOMY_ENABLED": "1"}):
                    ar.main([])
                data = json.loads((root / "output/anatomy_info.json").read_text())
            finally:
                os.chdir(old)
            self.assertEqual(data[0]["source"], "anatomy")
            self.assertTrue((root / "output/clips/scene_1.mp4").is_file())

    def test_spec_hash_cache_hits_without_blender(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = {"structures": ["lung_r"], "camera": {"preset": "static"}, "look": "xray", "seconds": 5, "width": 540, "height": 960, "fps": 30}
            digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
            cache = root / "anatomy_cache" / (digest + ".mp4")
            cache.parent.mkdir()
            cache.write_bytes(b"cached render")
            out = root / "cached.mp4"
            loop = {"structures": ["lung_r"], "camera": {"preset": "static"}, "look": "xray"}
            with patch.object(ar, "ROOT", root), patch("subprocess.run", side_effect=AssertionError("Blender should not run")):
                self.assertTrue(ar._render_live(loop, 5, out))
            self.assertEqual(out.read_bytes(), b"cached render")


if __name__ == "__main__":
    unittest.main()
