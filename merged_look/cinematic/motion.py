"""Measure how much the camera shakes, so it cannot come back unnoticed.

The owner rejected the first cinematic cut because the frame shook. The cause was
an ffmpeg zoompan snapping its crop to whole pixels. This measures the same thing
he saw: how far the picture moves between frames, and how unevenly it moves. A
smooth camera move gives an almost constant step; a snapping one gives a step
that jumps around.

Measured on the approved cut: 0.002-0.006 px. Measured on the rejected one: 0.62.
"""
from __future__ import annotations

import subprocess

# Pixels of unevenness at a 256-wide sample. Generous: the approved cut sits two
# orders of magnitude below it, the rejected one four times above.
MAX_JITTER = 0.15


def _frames(video, crop="500:700:520:520", width=256, height=358):
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
         f"crop={crop},scale={width}:{height},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, height, width).astype(np.float32)


def _shift(a, b):
    import numpy as np

    a = a - a.mean()
    b = b - b.mean()
    window = np.hanning(a.shape[0])[:, None] * np.hanning(a.shape[1])[None]
    spectrum = np.fft.fft2(a * window) * np.conj(np.fft.fft2(b * window))
    spectrum /= np.abs(spectrum) + 1e-9
    corr = np.real(np.fft.ifft2(spectrum))
    iy, ix = np.unravel_index(corr.argmax(), corr.shape)

    def subpixel(centre, before, after):
        denom = before - 2 * centre + after
        return 0.0 if denom == 0 else 0.5 * (before - after) / denom

    dy = iy + subpixel(corr[iy, ix], corr[(iy - 1) % corr.shape[0], ix],
                       corr[(iy + 1) % corr.shape[0], ix])
    dx = ix + subpixel(corr[iy, ix], corr[iy, (ix - 1) % corr.shape[1]],
                       corr[iy, (ix + 1) % corr.shape[1]])
    if dy > corr.shape[0] / 2:
        dy -= corr.shape[0]
    if dx > corr.shape[1] / 2:
        dx -= corr.shape[1]
    return dx, dy


def jitter(video) -> float:
    """Unevenness of the frame-to-frame motion, in pixels at a 256-wide sample."""
    import numpy as np

    frames = _frames(video)
    if len(frames) < 12:
        return 0.0
    steps = np.array([_shift(frames[i], frames[i + 1]) for i in range(len(frames) - 1)])
    # Scene cuts and clip boundaries are real, not shake.
    steps = steps[(np.abs(steps) < 3).all(axis=1)]
    if len(steps) < 8:
        return 0.0
    return float(np.abs(np.diff(steps, axis=0)).std())
