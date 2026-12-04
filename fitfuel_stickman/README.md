# fitfuel_stickman

Reusable scene renderer for FitFuel shorts. Hand-drawn-look stickman stills (thick black line,
red accent, white background) with light motion. No jointed rig.

```python
from fitfuel_stickman import render_frame, render_clip, pick_scene

sid = pick_scene("your muscle grows while you sleep")      # -> "s3"
frame = render_frame(sid, "muscle grows while you rest", t=0.5, duration=3.0)  # PIL.Image 1080x1920
render_clip(sid, "muscle grows while you rest", 3.0, "/tmp/scene.mp4", audio=None)  # 1080x1920 mp4
```

Signatures:
- `render_frame(scene: str, text: str = "", t: float = 0.0, duration: float = 3.0, size=(1080, 1920)) -> PIL.Image.Image`
- `render_clip(scene: str, text: str, duration: float, out_path: str, fps: int = 30, audio: str | None = None, size=(1080, 1920)) -> str`
- `pick_scene(text: str, default: str = "s6") -> str`
- `list_scenes() -> dict[str, str]`

`text` is an optional caption drawn at the bottom. Leave it empty if the pipeline draws its own captions.
Motion: pop-in (0.28 s, small overshoot), slow push 1.0 to 1.06, sideways drift on s3 and s4.
Needs Pillow and ffmpeg. Scenes live in `scenes/`, keywords and motion in `scenes.json`.

Adding a scene: generate a 9:16 white-background image in the same style, drop it in `scenes/`,
add an entry in `scenes.json`. New art needs an agent turn with the image tool; it cannot be generated in CI.
