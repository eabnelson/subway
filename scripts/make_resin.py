"""Draws site/resin.webp, the seamless ripples in the site's frosted panel.

Only needed to change the look. It needs numpy and Pillow: python3 scripts/make_resin.py
"""

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 1000
rng = np.random.default_rng(12)
fx, fy = np.meshgrid(np.fft.fftfreq(SIZE) * SIZE, np.fft.fftfreq(SIZE) * SIZE)


def noise(across, down, sharpness=2.0):
    """Smooth noise that repeats at the edges, with about this many waves each way."""
    size = np.hypot(fx / across, fy / down)
    field = np.fft.ifft2(np.fft.fft2(rng.standard_normal((SIZE, SIZE))) * np.exp(-(size**sharpness))).real
    return field / field.std()


def sample(field, x, y):
    """Reads between pixels, wrapping around the edges."""
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - x0, y - y0

    def at(i, j):
        return field[(y0 + j) % SIZE, (x0 + i) % SIZE]

    return (at(0, 0) * (1 - u) + at(1, 0) * u) * (1 - v) + (at(0, 1) * (1 - u) + at(1, 1) * u) * v


# Poured resin: slow swells, folded over themselves by a second set.
x, y = np.meshgrid(np.arange(SIZE, dtype=float), np.arange(SIZE, dtype=float))
height = sample(noise(2.2, 5.5), x + 46 * noise(2.5, 2.5), y + 46 * noise(2.5, 2.5)) * 30
height += noise(9, 14) * 1.5

dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / 2
dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / 2
normal = np.stack([-dx, -dy, np.ones_like(dx)])
normal /= np.linalg.norm(normal, axis=0)
light = np.array([-0.42, -0.62, 0.66])
half = light + [0, 0, 1]
half /= np.linalg.norm(half)

gloss = np.clip(np.tensordot(half, normal, 1), 0, 1) ** 70
shade = np.tensordot(light / np.linalg.norm(light), normal, 1)
shade -= shade.mean()
lift = gloss * 0.25 + np.clip(shade, 0, None) * 0.20 - np.clip(-shade, 0, None) * 0.55
alpha = np.clip(np.abs(lift) * 255, 0, 255)
white = np.where(lift > 0, 255, 0)
image = np.stack([white, white, white, alpha], -1).astype(np.uint8)
Image.fromarray(image, "RGBA").save(
    Path(__file__).resolve().parent.parent / "site" / "resin.webp", quality=82, alpha_quality=80, method=6
)
