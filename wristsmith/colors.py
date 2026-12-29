"""Color maths on NumPy arrays. Values go from 0 to 1."""

from __future__ import annotations

import numpy as np

SCREEN = 480
CENTER = SCREEN / 2
Y, X = np.mgrid[0:SCREEN, 0:SCREEN].astype(float)
RADIUS = np.hypot(X - CENTER, Y - CENTER) / CENTER  # 0 at the center, 1 at the edge
ANGLE = np.arctan2(Y - CENTER, X - CENTER)
DIAGONAL = (X + Y) / (2 * SCREEN)


def hex_rgb(color: str) -> np.ndarray:
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)]) / 255


def rgb8(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, amount):
    return a * (1 - amount) + b * amount


def to_hsv(rgb: np.ndarray):
    high, low = rgb.max(-1), rgb.min(-1)
    span = high - low
    r, g, b = np.moveaxis(rgb, -1, 0)
    divisor = np.where(span == 0, 1, span)
    hue = np.where(
        high == r, ((g - b) / divisor) % 6,
        np.where(high == g, (b - r) / divisor + 2, (r - g) / divisor + 4)) / 6
    saturation = span / np.where(high == 0, 1, high)
    return np.where(span == 0, 0, hue), saturation, high


def from_hsv(hue, saturation, value) -> np.ndarray:
    def channel(n):
        k = (n + (hue % 1) * 6) % 6
        return value - value * saturation * np.clip(np.minimum(k, 4 - k), 0, 1)

    return np.stack([channel(5), channel(3), channel(1)], -1)


def brighten(rgb: np.ndarray, gain: float) -> np.ndarray:
    """Multiply the light. Tones that are already bright are compressed, so they neither clip nor change hue."""
    high = np.maximum(rgb.max(-1), 1e-4)
    new = high * gain
    if gain > 1:
        new = np.where(new > 0.85, 0.85 + 0.15 * (1 - np.exp(-(new - 0.85) / 0.15)), new)
    return np.clip(rgb * (new / high)[..., None], 0, 1)


def shades(color: str) -> np.ndarray:
    """Four shades of one color, from dark to gleaming, to paint metal with."""
    c = hex_rgb(color)
    return np.stack([c * 0.42, c, mix(c, 1, 0.45), mix(c, 1, 0.82)])


def ramp(t: np.ndarray, colors: np.ndarray, stops=(0, 0.45, 0.78, 1)) -> np.ndarray:
    t = np.clip(t, 0, 1)
    return np.stack([np.interp(t, stops, colors[:, i]) for i in range(3)], -1)
