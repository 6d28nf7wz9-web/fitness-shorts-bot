"""Cinematic look: generate one filmed scene per script beat, then compose.

The approved look (2026-12-07) shoots the Short as a filmed scene instead of a
flat page: the fruit-headed presenter stands in a dark gym lit by an amber lamp
and a cool window, the heading and the scientific figure sit in a lit panel above
his head, captions run word by word under him, and the counter counts days.

Every scene image is generated from one pinned reference frame so the face, the
shirt and the build stay identical. If a scene drifts from that reference, the
build fails loudly and merged_look.py keeps the current look for that day.
"""
from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "reference.png"

# Checked against the Gemini image-generation docs on 2026-12-07. Nano Banana 2
# is the model Google recommends for multi-reference consistency, which is the
# whole job here; 2.5 Flash Image is legacy (discontinued 2026-10-02) but kept
# last in case the newer IDs move. The first model that returns an image wins.
MODEL_CANDIDATES = (
    "gemini-3.1-flash-image",
    "gemini-3-pro-image",
    "gemini-3.1-flash-lite-image",
    "gemini-2.5-flash-image",
)

SCENE_PROMPT = (
    "Keep the exact same man as in the reference image: glossy orange fruit head with one green "
    "leaf, black handlebar moustache, plain clean white t-shirt, charcoal trousers, white sneakers, "
    "same muscular build and same face. Photorealistic cinematic film still in the same dark gym with "
    "an amber lamp and cool window light, wet concrete floor with a real contact shadow and "
    "reflections, same teal and amber grade, shallow depth of field. Full body visible, camera at "
    "chest height, vertical 9:16, the top quarter of the frame is empty dark gym, no text, no "
    "watermark. Pose for this scene: {pose}"
)

# Varying only the pose and the camera keeps the character recognisable.
POSES = (
    "standing upright, left arm open in a presenting gesture, right hand in his pocket, facing camera",
    "turned slightly to his left, both hands open in front of his chest as if explaining, looking at camera",
    "pointing with his right index finger toward the camera, other hand on his hip",
    "mid-stride walking toward the camera along the gym aisle, relaxed arms swinging",
    "arms crossed, confident, head tilted slightly, standing in the centre of the aisle",
)


class CinematicError(RuntimeError):
    """The cinematic build cannot be trusted for this video."""


@dataclass
class DriftReport:
    ok: bool
    detail: str


def _load_rgb(path: Path):
    from PIL import Image

    return Image.open(path).convert("RGB")


def _fractions(image) -> dict:
    """Colour coverage that survives a change of pose but not a change of character."""
    import numpy as np

    a = np.asarray(image, dtype=np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    orange = (r > 110) & (r > g * 1.25) & (g > b * 1.30)
    white = (a.min(axis=2) > 140) & ((a.max(axis=2) - a.min(axis=2)) < 40)
    return {"orange": float(orange.mean()), "white": float(white.mean())}


def drift_report(generated: Path, reference: Path = REFERENCE) -> DriftReport:
    """Gross drift only: wrong or missing fruit head, missing white shirt.

    This cannot judge whether the face is the same person. It catches the
    failures that would ship a different character, and it is deliberately
    loose so a change of pose or light does not trip it.
    """
    ref = _fractions(_load_rgb(reference))
    gen = _fractions(_load_rgb(generated))
    if gen["orange"] < 0.004:
        return DriftReport(False, f"no fruit head found (orange coverage {gen['orange']:.4f})")
    if gen["white"] < 0.010:
        return DriftReport(False, f"no white shirt found (white coverage {gen['white']:.4f})")
    for key in ("orange", "white"):
        ratio = gen[key] / max(ref[key], 1e-6)
        if not 0.35 <= ratio <= 2.6:
            return DriftReport(False, f"{key} coverage {ratio:.2f}x the reference")
    return DriftReport(True, f"orange {gen['orange']:.3f} white {gen['white']:.3f}")


def _generate_once(prompt: str, out_path: Path) -> str:
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise CinematicError("GEMINI_API_KEY is not set")
    client = genai.Client(api_key=api_key)
    ref = types.Part.from_bytes(data=REFERENCE.read_bytes(), mime_type="image/png")
    # Without response_modalities=["IMAGE"] the model is free to answer in text.
    try:
        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="9:16"),
        )
    except Exception:  # older SDK without ImageConfig
        config = None
    errors = []
    for model in MODEL_CANDIDATES:
        try:
            kwargs = {"model": model, "contents": [prompt, ref]}
            if config is not None:
                kwargs["config"] = config
            response = client.models.generate_content(**kwargs)
        except Exception as exc:  # quota, retired model, network
            errors.append(f"{model}: {exc}")
            continue
        for candidate in getattr(response, "candidates", None) or []:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", None) or []:
                inline = getattr(part, "inline_data", None)
                if inline is not None and getattr(inline, "data", None):
                    out_path.write_bytes(inline.data)
                    return model
        errors.append(f"{model}: no image in the response")
    raise CinematicError("no image model returned a frame: " + " | ".join(errors))


def generate_scene(index: int, out_path: Path) -> str:
    """Generate one scene image, retrying quota errors, then check it for drift."""
    prompt = SCENE_PROMPT.format(pose=POSES[index % len(POSES)])
    last = None
    for attempt in range(3):
        try:
            model = _generate_once(prompt, out_path)
            break
        except CinematicError as exc:
            last = exc
            time.sleep(8 * (attempt + 1))
    else:
        raise CinematicError(f"scene {index + 1}: {last}")
    report = drift_report(out_path)
    print(f"CINEMATIC: scene {index + 1} from {model} - {report.detail}", flush=True)
    if not report.ok:
        raise CinematicError(f"scene {index + 1} drifted from the reference: {report.detail}")
    return model


def generate_all(scenes, out_dir: Path) -> list[Path]:
    """One image per script scene, in order. Fails the whole build on any drift."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(len(scenes)):
        path = out_dir / f"scene{i + 1}.png"
        generate_scene(i, path)
        paths.append(path)
    return paths


def reference_png_b64() -> str:
    return base64.b64encode(REFERENCE.read_bytes()).decode("ascii")
