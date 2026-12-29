"""Digits and numerals, from the letter shapes to the finish.

There are two kinds of font. The .ttf ones come from fonts/ or from your computer.
The "drawn" ones are made here: each digit is a list of strokes followed by a
chiseled nib (gothic), a thinning brush, a marker or a round tip. They only have
digits and I, V, X.
"""

from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .colors import from_hsv, hex_rgb, mix, ramp, shades
from .i18n import UserError
from .options import DRAWN_FONTS

K = 4  # draw four times larger, shrink at the end
FONTS = Path(__file__).parent / "fonts"

# Coordinates: width 1, height 1.7, y pointing down.
STRAIGHT = {
    "0": [[(.5, .05), (1, .4), (1, 1.3), (.5, 1.65), (0, 1.3), (0, .4), (.5, .05)]],
    "1": [[(.15, .35), (.55, .05), (.55, 1.65)]],
    "2": [[(0, .4), (.5, .05), (1, .4), (1, .75), (0, 1.3), (.5, 1.65), (1, 1.3)]],
    "3": [[(0, .35), (.5, .05), (1, .35), (1, .62), (.5, .85), (1, 1.08), (1, 1.35), (.5, 1.65), (0, 1.35)]],
    "4": [[(.72, 1.65), (.72, .05), (0, .95), (0, 1.12), (1.05, 1.12)]],
    "5": [[(1, .1), (0, .1), (0, .8), (.5, .6), (1, .92), (1, 1.32), (.5, 1.65), (0, 1.35)]],
    "6": [[(1, .38), (.5, .05), (0, .38), (0, 1.32), (.5, 1.65), (1, 1.32), (1, 1.0), (.5, .72), (0, 1.0)]],
    "7": [[(0, .3), (.12, .1), (1, .1), (.4, 1.65)]],
    "8": [[(.5, .05), (1, .32), (1, .6), (0, 1.08), (0, 1.36), (.5, 1.65), (1, 1.36), (1, 1.08), (0, .6), (0, .32), (.5, .05)]],
    "I": [[(.5, .05), (.5, 1.65)]],
    "V": [[(0, .05), (0, .95), (.5, 1.65), (1, .95), (1, .05)]],
    "X": [[(0, .05), (0, .4), (1, 1.3), (1, 1.65)], [(1, .05), (1, .4), (0, 1.3), (0, 1.65)]],
}
STRAIGHT["9"] = [[(1 - x, 1.7 - y) for x, y in STRAIGHT["6"][0]]]

CURVED = {
    "0": [[(.5, .06), (.93, .4), (.95, 1.15), (.5, 1.62), (.05, 1.25), (.07, .45), (.5, .06)]],
    "1": [[(.1, .4), (.55, .08), (.52, .85), (.5, 1.62)]],
    "2": [[(.02, .45), (.3, .1), (.8, .12), (.95, .5), (.6, 1.0), (.05, 1.55), (.5, 1.52), (1.02, 1.56)]],
    "3": [[(.05, .25), (.5, .06), (.92, .35), (.75, .7), (.4, .82), (.85, .95), (.98, 1.3), (.55, 1.62), (.02, 1.45)]],
    "4": [[(.6, .08), (.32, .6), (.02, 1.1), (.5, 1.12), (1.04, 1.08)], [(.76, .62), (.74, 1.1), (.72, 1.62)]],
    "5": [[(.92, .1), (.55, .1), (.2, .13), (.12, .72), (.55, .66), (.95, 1.02), (.78, 1.5), (.35, 1.62), (.02, 1.46)]],
    "6": [[(.85, .1), (.35, .5), (.05, 1.1), (.3, 1.58), (.8, 1.52), (.95, 1.1), (.6, .85), (.15, 1.05)]],
    "7": [[(.02, .14), (.5, .1), (1.0, .12), (.7, .8), (.42, 1.62)]],
    "8": [[(.5, .82), (.12, .48), (.5, .07), (.88, .48), (.5, .82), (.03, 1.25), (.5, 1.62), (.97, 1.25), (.5, .82)]],
    "9": [[(.88, .6), (.5, .85), (.1, .6), (.2, .18), (.65, .06), (.93, .4), (.88, 1.0), (.62, 1.62)]],
    "I": [[(.52, .08), (.48, .85), (.5, 1.62)]],
    "V": [[(0, .08), (.25, .85), (.5, 1.6)], [(.5, 1.6), (.8, .8), (1.02, .05)]],
    "X": [[(.02, .08), (.5, .85), (1.0, 1.62)], [(1.0, .06), (.5, .85), (0, 1.6)]],
}


def _smooth(points) -> np.ndarray:
    """Catmull-Rom curve through every point."""
    p = np.array([points[0], *points, points[-1]], float)
    t = np.linspace(0, 1, 18)[:, None]
    return np.concatenate([
        0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)
        for a, b, c, d in zip(p, p[1:], p[2:], p[3:])])


def _drag_nib(d: ImageDraw.ImageDraw, points: np.ndarray, nib: float) -> None:
    """Drag a chiseled nib along the points, filling its trail."""
    shape = np.array([(-.62, -.10), (.62, -.60), (.62, .10), (-.62, .60)]) * nib
    for a, b in zip(points, points[1:]):
        for end in (a, b):
            d.polygon([tuple(v) for v in shape + end], fill=255)
        for u, v in zip(shape, np.roll(shape, -1, axis=0)):
            d.polygon([tuple(a + u), tuple(a + v), tuple(b + v), tuple(b + u)], fill=255)


def _drawn(text: str, font: str, height: float) -> np.ndarray:
    gothic = font == "gothic"
    nib = height * {"gothic": 0.135, "brush": 0.20, "marker": 0.185, "round": 0.20}[font]
    unit = (height - nib) / 1.7
    width = unit * (0.74 if gothic else 0.80)
    margin = round(nib + 8)
    canvas = Image.new("L", (int(height * (len(text) + 1)) + 2 * margin, int(height) + 2 * margin))
    d = ImageDraw.Draw(canvas)
    x = margin + nib
    for char in text:
        if char == ":":
            for y in (0.55, 1.25):
                cy, r = margin + nib / 2 + y * unit, nib * 0.62
                d.ellipse((x - r, cy - r, x + r, cy + r), fill=255)
            x += nib * 1.6
            continue
        inset = {"I": 0.33, "1": 0.1}.get(char, 0)
        for stroke in (STRAIGHT if gothic else CURVED)[char]:
            points = np.array(stroke, float) if gothic else _smooth(stroke)
            points = np.column_stack([x + (points[:, 0] - inset) * width, margin + nib / 2 + points[:, 1] * unit])
            if gothic:
                _drag_nib(d, points, nib)
                continue
            for i, (px, py) in enumerate(points):
                t = i / len(points)
                if font == "brush":  # starts loaded and runs dry
                    radius = nib / 2 * (1.25 - 0.85 * t + 0.25 * np.sin(np.pi * t))
                elif font == "marker":
                    radius = nib / 2 * (0.92 + 0.16 * np.sin(3 * t + 1))
                else:
                    radius = nib / 2
                d.ellipse((px - radius, py - radius, px + radius, py + radius), fill=255)
        x += width * {"I": 0.34, "1": 0.7}.get(char, 1.0) + nib * (1.55 if gothic else 1.25)
    return np.asarray(canvas)


@functools.lru_cache(maxsize=64)
def _open_font(path: str, pixels: int) -> ImageFont.FreeTypeFont:
    try:
        font = ImageFont.truetype(path, pixels)
    except OSError:
        raise UserError("Could not open the font {path}.", path=path) from None
    try:
        names = font.get_variation_names()
    except OSError:
        return font  # plain font, without weights
    font.set_variation_by_name(b"Bold" if b"Bold" in names else names[-1])
    return font


def _ttf(text: str, font: str, height: float) -> np.ndarray:
    path = font if font.lower().endswith((".ttf", ".otf")) else str(FONTS / f"{font}.ttf")
    zero = _open_font(path, 400).getbbox("0")
    f = _open_font(path, max(8, round(400 * height / (zero[3] - zero[1]))))
    top, bottom = f.getbbox("0")[1::2]
    left, _, right, _ = f.getbbox(text)
    margin = 40
    canvas = Image.new("L", (int(right - left) + 2 * margin, int(bottom - top) + 2 * margin))
    ImageDraw.Draw(canvas).text((margin - left, margin - top), text, font=f, fill=255)
    return np.asarray(canvas)


def _mask(text: str, font: str, height: int) -> np.ndarray:
    return (_drawn if font in DRAWN_FONTS else _ttf)(text, font, height * K)


def _depth(mask: np.ndarray, limit: int) -> np.ndarray:
    """Distance to the edge of the letter, counted in erosions, up to the limit."""
    image = Image.fromarray(((mask > 127) * 255).astype("uint8"))
    total = np.zeros(mask.shape)
    for step in range(limit):
        total += np.asarray(image) > 0
        # alternating square and cross approximates a circle
        image = image.filter(ImageFilter.MinFilter(3)) if step % 2 else _erode_cross(image)
    return total


def _erode_cross(image: Image.Image) -> Image.Image:
    a = np.pad(np.asarray(image), 1, mode="edge")
    return Image.fromarray(np.minimum.reduce([a[1:-1, 1:-1], a[:-2, 1:-1], a[2:, 1:-1], a[1:-1, :-2], a[1:-1, 2:]]))


def _grow(mask: np.ndarray, radius: float) -> np.ndarray:
    """Thicken the letter, keeping a firm edge with rounded corners."""
    if radius <= 0:
        return mask / 255
    steps = max(1, round(radius))
    image = Image.fromarray(255 - mask)
    for step in range(steps):
        image = image.filter(ImageFilter.MinFilter(3)) if step % 2 else _erode_cross(image)
    return 1 - np.asarray(image.filter(ImageFilter.GaussianBlur(1.5))) / 255


def paint(mask: np.ndarray, op: dict, shift: float = 0.0) -> Image.Image:
    """Apply finish and outline. shift moves the holo colors from one numeral to the next."""
    finish, color, color2 = op["finish"], hex_rgb(op["color"]), hex_rgb(op["color2"])
    outline_width = op["outline_width"] * K
    margin = round(outline_width) + (9 * K if finish == "neon" else 2 * K)
    mask = np.pad(mask, margin)
    height, width = mask.shape
    y, x = np.mgrid[0:height, 0:width].astype(float)
    v = np.clip((y - margin) / max(1, height - 2 * margin), 0, 1)
    h = np.clip((x - margin) / max(1, width - 2 * margin), 0, 1)
    inside = mask / 255

    light = np.zeros(mask.shape)
    depth = None
    if finish in ("metal", "hollow", "striped", "holo", "stars"):
        depth = _depth(mask, 4 * K)
        relief = Image.fromarray((np.minimum(depth, 3.2 * K) * 16).astype("uint8")).filter(ImageFilter.BoxBlur(2))
        dy, dx = np.gradient(np.asarray(relief).astype(float) / 16)
        light = np.clip(-(dx + dy) * 0.75, -1, 1) * inside  # light from the top left
    stripes = np.sin((x + y) / (3.1 * K)) > 0

    if finish == "metal":
        rgb = ramp(0.62 - 0.22 * v + 0.38 * light, shades(op["color"]))
    elif finish == "chrome":
        pale = mix(color, 1, 0.55)
        rgb = ramp(v, np.stack([pale, color, color2, mix(color, 1, 0.25)]), (0, 0.48, 0.52, 1))
    elif finish == "hollow":
        edge = np.clip((4 * K - depth) / K, 0, 1)[..., None]
        rgb = mix(color2 * (1.4 - 0.5 * v[..., None]), color * (1 + 0.22 * light[..., None]), edge)
    elif finish == "striped":
        edge = np.clip((2.6 * K - depth) / K, 0, 1)[..., None]
        fill = np.where(stripes[..., None], color2, mix(color2, 1, 0.22))
        rgb = mix(fill, color * (1 + 0.22 * light[..., None]), edge)
    elif finish == "holo":
        rgb = from_hsv(0.88 - 0.15 * (h + v) - shift, 0.8, 1.0) + 0.10 * light[..., None]
    elif finish == "stars":
        px, py = (x / (7 * K)) % 1 - 0.5, (y / (7 * K)) % 1 - 0.5
        gleam = np.clip(1.6 - 5 * np.sqrt(np.abs(px * py)) - 1.2 * np.hypot(px, py), 0, 1)
        rgb = mix(color, color2, np.clip(0.35 * h + 0.65 * v, 0, 1)[..., None])
        rgb = rgb * (0.80 + 0.28 * gleam[..., None]) + 0.10 * light[..., None]
    elif finish == "neon":
        rgb = np.ones((*mask.shape, 1)) * mix(color, 1, 0.75)
    else:
        rgb = np.ones((*mask.shape, 1)) * color

    outside = _grow(mask, outline_width)
    alpha = np.maximum(outside, inside)
    rgb = np.clip(rgb, 0, 1) * inside[..., None] + hex_rgb(op["outline"]) * (1 - inside[..., None])
    if finish == "neon":
        glow = np.asarray(Image.fromarray((outside * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(3.2 * K))) / 255
        glow = np.clip(glow * 1.7, 0, 1)
        rgb = np.where(alpha[..., None] > 0.02, mix(color, rgb, alpha[..., None]), color)
        alpha = np.maximum(alpha, glow)
    image = Image.fromarray((np.dstack([rgb, alpha]) * 255).astype("uint8"), "RGBA")
    return image.convert("RGBa").resize((max(1, width // K), max(1, height // K)), Image.LANCZOS).convert("RGBA")


def write(text: str, op: dict, shift: float = 0.0) -> Image.Image:
    """A finished text, trimmed close to its shape."""
    mask = _mask(text, op["font"], op["size"])
    rows, cols = np.where(mask > 60)
    return paint(mask[rows.min():rows.max() + 1, cols.min():cols.max() + 1], op, shift)


def digits(op: dict) -> dict[str, Image.Image]:
    """The ten digits, all equally wide so the time does not jitter, plus the colon."""
    masks = {}
    for char in "0123456789:":
        m = _mask(char, op["font"], op["size"])
        cols = np.where(m.max(0) > 60)[0]
        masks[char] = m[:, cols.min():cols.max() + 1]
    width = max(m.shape[1] for c, m in masks.items() if c != ":")
    rows = np.where(np.max([m.max(1) for m in masks.values()], axis=0) > 60)[0]
    ready = {}
    for char, m in masks.items():
        m = m[rows.min():rows.max() + 1]
        spare = 0 if char == ":" else width - m.shape[1]
        ready[char] = paint(np.pad(m, ((0, 0), (spare // 2, spare - spare // 2))), op)
    return ready
