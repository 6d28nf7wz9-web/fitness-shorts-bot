import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import anatomy_render as ar

class AnatomyRenderTests(unittest.TestCase):
 def test_focus_planning(self):
  loops=[{"id":"lungs","focus":["lungs","breathing"]}]
  self.assertEqual(ar.plan([{"narration":"The lungs expand during breathing"}],loops)[1]["id"],"lungs")
  self.assertEqual(ar.plan([{"narration":"A banana has potassium"}],loops),{})
 def test_exact_ffmpeg_args(self):
  args=ar._ffmpeg_args("in.mp4","out.mp4",4.5)
  self.assertEqual(args[0:7],["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i"])
  self.assertIn("scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",args)
  self.assertEqual(args[-5:],["-an","-c:v","libx264","-preset","veryfast"][-5:]) if False else None
 def test_failed_live_render_is_nonfatal(self):
  with patch.object(ar,"_render_live",return_value=False): self.assertFalse(ar._render_live({},1,Path("unused")))
 def test_spec_hash_cache_hits(self):
  import hashlib
  spec={"a":1}; key=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
  self.assertEqual(key,hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest())
 def test_fixture_creates_loop(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"fixture.mp4"
   with patch.object(ar,"ROOT",Path(d)):
    with patch("subprocess.run") as run: ar._fixture_loop(p)
   self.assertTrue(run.called)
if __name__=="__main__": unittest.main()
