"""Backgrounds and minute ticks."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .art import open_image
from .colors import ANGLE, CENTER, DIAGONAL, RADIUS, SCREEN, X, Y, brighten, hex_rgb, mix, rgb8


def _sunburst(color, _color2):
    """Metal brushed from the center outwards, with two opposite reflections."""
    sheen = (0.5 + 0.5 * np.cos(2 * ANGLE - 1.2)) ** 1.5
    threads = np.random.default_rng(7).normal(0, 1, 1440)
    threads = np.convolve(np.r_[threads[-4:], threads, threads[:4]], np.ones(9) / 9, "valid")
    thread = threads[((ANGLE + np.pi) / (2 * np.pi) * 1439.99).astype(int)]
    light = (0.17 + 0.30 * sheen + 0.05 * thread) * (0.75 + 0.35 * RADIUS)
    return light[..., None] * color


def _solid(color, _color2):
    return np.ones((SCREEN, SCREEN, 1)) * color


def _gradient(color, color2):
    return mix(color2, color, np.clip(RADIUS, 0, 1)[..., None])


def _vinyl(color, color2):
    """The grooves of a vinyl record, with a cross shaped reflection."""
    groove = 0.5 + 0.5 * np.sin(RADIUS * CENTER * 1.6)
    sheen = np.abs(np.cos(2 * ANGLE + 0.7)) ** 6
    return mix(color2, color, (0.10 + 0.16 * groove + 0.45 * sheen * (0.6 + 0.4 * groove))[..., None])


def _guilloche(color, color2):
    """An engraved rosette, as seen on pocket watches."""
    wave = np.sin(RADIUS * 60 + 5 * np.sin(ANGLE * 12)) * np.sin(RADIUS * 60 - 5 * np.sin(ANGLE * 12))
    brightness = 0.25 + 0.20 * wave + 0.20 * (0.5 + 0.5 * np.cos(2 * ANGLE - 1.2))
    return mix(color2, color, np.clip(brightness, 0, 1)[..., None])


def _carbon(color, color2):
    """Woven fiber: small squares that alternate the thread direction."""
    side = 12
    swap = ((X // side + Y // side) % 2).astype(bool)
    curve = np.where(swap, np.sin(np.pi * (X % side) / side), np.sin(np.pi * (Y % side) / side))
    base = np.where(swap, 0.16, 0.08) + 0.16 * curve
    return mix(color2, color, (base * (1.15 - 0.5 * RADIUS))[..., None])


def _honeycomb(color, color2):
    step = 26.0
    low = np.full((SCREEN, SCREEN), 1e9)
    runner_up = low.copy()
    height = step * np.sqrt(3)
    for shift_x, shift_y in ((0, 0), (step / 2, height / 2)):
        for dx in (0, step):
            for dy in (0, height):
                d = np.hypot((X + shift_x) % step - dx, (Y + shift_y) % height - dy)
                runner_up = np.minimum(runner_up, np.maximum(d, low))
                low = np.minimum(low, d)
    edge = np.clip(1 - (runner_up - low) / 3.0, 0, 1)
    return mix(color2, color, (0.05 + 0.10 * DIAGONAL + 0.55 * edge * (0.4 + 0.6 * RADIUS))[..., None])


def _dots(color, color2):
    step = 16
    row = (Y // step).astype(int) % 2
    d = np.hypot((X + row * step / 2) % step - step / 2, Y % step - step / 2)
    radius = 1.2 + 4.0 * np.clip(RADIUS, 0, 1)
    return mix(color2, color, (np.clip(radius - d + 0.5, 0, 1) * 0.6)[..., None])


def _stars(color, color2):
    rng = np.random.default_rng(12)
    sky = np.zeros((SCREEN, SCREEN))
    for cx, cy, radius in rng.uniform((60, 60, 60), (420, 420, 150), (5, 3)):
        sky += 0.16 * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / radius ** 2)
    for cx, cy, strength in zip(rng.uniform(0, SCREEN, 260), rng.uniform(0, SCREEN, 260), rng.exponential(0.35, 260)):
        x, y = int(cx), int(cy)
        patch = np.s_[max(0, y - 5):y + 6, max(0, x - 5):x + 6]
        sky[patch] += strength * np.exp(-((X[patch] - cx) ** 2 + (Y[patch] - cy) ** 2) / 1.3)
    return mix(color2, color, np.clip(sky, 0, 1)[..., None])


STYLES = {
    "sunburst": _sunburst, "solid": _solid, "gradient": _gradient, "vinyl": _vinyl,
    "guilloche": _guilloche, "carbon": _carbon, "honeycomb": _honeycomb,
    "dots": _dots, "stars": _stars,
}


def ticks(style: str, color: str) -> Image.Image:
    k = 3
    layer = Image.new("RGBA", (SCREEN * k, SCREEN * k))
    d = ImageDraw.Draw(layer)
    ink = rgb8(color) + (255,)

    def point(radius, angle):
        return (CENTER + radius * np.sin(angle)) * k, (CENTER - radius * np.cos(angle)) * k

    if style == "railroad":
        for radius in (238, 226):
            d.ellipse([(CENTER - radius) * k, (CENTER - radius) * k, (CENTER + radius) * k, (CENTER + radius) * k], outline=ink, width=k)
    for i in range(60):
        angle, is_hour = np.pi * i / 30, i % 5 == 0
        if style == "lines":
            d.line([point(241, angle), point(226 if is_hour else 233, angle)], fill=ink, width=(5 if is_hour else 2) * k)
        elif style == "hours" and is_hour:
            d.line([point(241, angle), point(214 if i % 15 == 0 else 222, angle)], fill=ink, width=6 * k)
        elif style == "railroad":
            d.line([point(238, angle), point(226, angle)], fill=ink, width=(6 if is_hour else 1) * k)
        elif style == "dots":
            x, y = point(230, angle)
            radius = (4.5 if is_hour else 1.6) * k
            d.ellipse((x - radius, y - radius, x + radius, y + radius), fill=ink)
    return layer.resize((SCREEN, SCREEN), Image.LANCZOS)


def prepare(op: dict) -> Image.Image:
    if op["style"] == "image" and op["image"]:
        photo = ImageOps.fit(open_image(op["image"]).convert("RGB"), (SCREEN, SCREEN), Image.LANCZOS)
        rgb = np.asarray(photo).astype(float) / 255
    else:
        rgb = STYLES.get(op["style"], _solid)(hex_rgb(op["color"]), hex_rgb(op["color2"]))
    rgb = brighten(np.clip(rgb, 0, 1), op["brightness"])
    canvas = Image.fromarray((rgb * 255).astype("uint8"), "RGB").convert("RGBA")
    if op["ticks"] != "none":
        canvas.alpha_composite(ticks(op["ticks"], op["tick_color"]))
    return canvas
