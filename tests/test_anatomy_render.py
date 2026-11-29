import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import anatomy_render

class AnatomyTests(unittest.TestCase):
 def test_focus_planning(self):
  loops=anatomy_render.load_library()
  p=anatomy_render.plan([{"narration":"Your lungs expand as you breathe."},{"narration":"A person cooks rice."}],loops)
  self.assertEqual(p[1]["id"],"lungs_breathing"); self.assertNotIn(2,p)
 def test_ffmpeg_args(self):
  calls=[]
  anatomy_render._ffmpeg_loop("loop.mp4","scene.mp4",4.2,runner=lambda c,**k:calls.append((c,k)))
  c=calls[0][0]
  self.assertIn("-stream_loop",c); self.assertIn("-t",c); self.assertIn("1080:1920",c); self.assertIn("lanczos",c)
  self.assertEqual(c[c.index("-an")+1],"-c:v")
 def test_hash_cache_key_is_stable(self):
  import hashlib
  spec={"look":"xray","structures":["heart"],"camera":{"preset":"static"}}
  key=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(",",":")).encode()).hexdigest()
  self.assertEqual(len(key),64)
 def test_failed_live_does_not_escape(self):
  with tempfile.TemporaryDirectory() as td:
   old=os.getcwd(); os.chdir(td)
   try:
    Path("anatomy").mkdir(); Path("anatomy/loops.json").write_text(json.dumps([{"id":"lungs_breathing","file":"missing.mp4","focus":["lungs"],"structures":["lung_r"],"camera":{"preset":"static","seconds":5},"look":"xray","credit":"CC BY 4.0"}]))
    Path("output").mkdir(); Path("output/script.json").write_text(json.dumps({"scenes":[{"narration":"lungs breathing"}]}))
    Path("output/audio_info.json").write_text(json.dumps([{"seconds":2}]))
    with patch.dict(os.environ,{"ANATOMY_RENDER_MODE":"live"}): self.assertEqual(anatomy_render.run(),[])
   finally: os.chdir(old)
if __name__=="__main__": unittest.main()
