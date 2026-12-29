"""Backgrounds and minute ticks."""

from __future__ import annotations

import functools

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .art import FONTS, open_image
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


def _smooth_noise(seed: int, scale: float, octaves: int = 4) -> np.ndarray:
    """Clouds from 0 to 1, made of blurred random grids."""
    rng, total = np.random.default_rng(seed), np.zeros((SCREEN, SCREEN))
    for i in range(octaves):
        cells = max(2, round(SCREEN / scale * 2 ** i)) + 3
        grid = Image.fromarray(rng.random((cells, cells)).astype("float32"))
        total += np.asarray(grid.resize((SCREEN, SCREEN), Image.BICUBIC)) / 2 ** i
    return (total - total.min()) / np.ptp(total)


def _threads(seed: int, size: int, blur: int) -> np.ndarray:
    values = np.random.default_rng(seed).normal(0, 1, size + blur - 1)
    return np.convolve(values, np.ones(blur) / blur ** .5, "valid")


def _brushed(color, color2):
    """Steel brushed sideways, with a band of light across it."""
    lines = _threads(3, SCREEN, 2)[:, None] * .035 + _smooth_noise(4, 200, 2) * .06
    band = np.exp(-((Y - X * .25 - 130) / 105) ** 2) + .6 * np.exp(-((Y - X * .25 - 390) / 70) ** 2)
    return mix(color2, color, np.clip(.24 + lines + .42 * band, 0, 1)[..., None])


def _clous(color, color2):
    """Clous de Paris: rows of tiny pyramids."""
    side = 15
    u, v = ((X + Y) / 2 ** .5) % side / side - .5, ((X - Y) / 2 ** .5) % side / side - .5
    face = np.where(np.abs(u) > np.abs(v), np.where(u > 0, .16, .62), np.where(v > 0, .30, .46))
    ridge = np.clip((np.maximum(np.abs(u), np.abs(v)) - .43) / .07, 0, 1)
    return mix(color2, color, (face * (1 - .65 * ridge) * (1.15 - .5 * RADIUS))[..., None])


def _geneva(color, color2):
    """Geneva stripes, the decoration of fine movements."""
    across = ((X + Y * .35) % 44) / 44
    grain = .05 * np.sin((Y - X * .3) * 1.9 + 9 * across)
    return mix(color2, color, np.clip(.12 + .52 * across ** 1.6 + grain + .10 * (1 - RADIUS), 0, 1)[..., None])


def _waves(color, color2):
    """Seigaiha, the overlapping waves of Japanese prints."""
    radius, height = 32.0, np.full((SCREEN, SCREEN), np.nan)
    # rows further down are in front, so the last one painted wins
    for row in range(-1, int(SCREEN / (radius / 2)) + 3):
        shift = radius * (row % 2)
        d = np.hypot((X + shift) % (2 * radius) - radius, Y - row * radius / 2)
        height = np.where((d <= radius) & (Y <= row * radius / 2 + 1), d / radius, height)
    height = np.nan_to_num(height, nan=1)
    line = np.clip(np.sin(height * np.pi * 7 + 1.4) * 3, 0, 1)
    return mix(color2, color, (.06 + (.24 + .30 * height) * line * (1.1 - .4 * RADIUS))[..., None])


def _marble(color, color2):
    """Polished stone with thin veins."""
    cloud = _smooth_noise(21, 170, 5)
    veins = np.abs(np.sin((X * .6 + Y) / 74 + cloud * 9))
    fine = np.abs(np.sin((X - Y * .4) / 41 + cloud * 13))
    amount = .10 + .22 * cloud + .75 * np.exp(-(veins / .055) ** 1.1) + .30 * np.exp(-(fine / .04))
    return mix(color2, color, np.clip(amount, 0, 1)[..., None])


def _nebula(color, color2):
    """Clouds of gas in two colors, with stars."""
    a, b = _smooth_noise(31, 230, 5), _smooth_noise(32, 190, 5)
    gas = np.clip((a - .38) * 1.9, 0, 1) ** 1.5
    glow = np.clip((b - .45) * 1.9, 0, 1) ** 1.6
    space = gas[..., None] * color + glow[..., None] * color2 * .9 + (gas * glow)[..., None] * .5
    return np.clip(space * .85 + _stars(np.ones(3), np.zeros(3)) * .9 + .012, 0, 1)


def _topographic(color, color2):
    """Contour lines of a map."""
    level = _smooth_noise(44, 260, 3) * 15
    slope = np.hypot(*np.gradient(level)) + 1e-4
    near = np.abs(level - np.round(level)) / slope
    main = np.round(level) % 4 == 0
    line = np.clip(np.where(main, 1.7, 1.0) - near + .4, 0, 1) * np.where(main, .75, .42)
    return mix(color2, color, (.03 + line)[..., None])


def _mosaic(color, color2):
    """Pieces of stained glass."""
    rng = np.random.default_rng(8)
    cells = [(x + rng.uniform(-19, 19), y + rng.uniform(-19, 19)) for y in range(-30, 540, 52) for x in range(-30, 540, 52)]
    low, next_low, owner = np.full((SCREEN, SCREEN), 1e9), np.full((SCREEN, SCREEN), 1e9), np.zeros((SCREEN, SCREEN), int)
    for i, (cx, cy) in enumerate(cells):
        d = np.hypot(X - cx, Y - cy)
        next_low = np.where(d < low, low, np.minimum(next_low, d))
        owner = np.where(d < low, i, owner)
        low = np.minimum(low, d)
    glass = rng.uniform(.10, .78, len(cells))[owner] * (1.08 - .012 * low)
    lead = np.clip((next_low - low - 1.5) / 2.2, 0, 1)
    return mix(color2, color, np.clip(glass, 0, 1)[..., None]) * (.10 + .90 * lead)[..., None]


def _sunset(color, color2):
    """The striped sun and the neon grid of the eighties."""
    horizon = 292
    sky = mix(color2, color * .55, np.clip(Y / horizon, 0, 1)[..., None] ** 2.2)
    d = np.hypot(X - CENTER, Y - 196)
    stripes = np.where((Y > 190) & ((Y - 190) % 17 < (Y - 190) / 11), 0, 1)
    disc = np.clip(94 - d + .5, 0, 1) * stripes
    sun = mix(np.array([1, .86, .42]), color, np.clip((Y - 102) / 170, 0, 1)[..., None])
    scene = mix(sky, sun, disc[..., None])
    depth = np.maximum(Y - horizon, .6)
    lines = np.abs(((X - CENTER) / depth * 1.9 + .5) % 1 - .5) * depth / 1.9
    rows = np.abs((520 / depth + .5) % 1 - .5) * depth ** 2 / 520
    grid = np.clip(1.5 - np.minimum(lines, rows), 0, 1) * np.clip(depth / 40, .25, 1)
    ground = color2 * .6 + grid[..., None] * color * .95
    return np.where((Y > horizon)[..., None], ground, scene)


def _wood(color, color2):
    """Planks with their grain."""
    plank = (X // 80).astype(int)
    rng = np.random.default_rng(15)
    tone, shift = rng.uniform(.30, .52, 7)[plank], rng.uniform(0, 900, 7)[plank]
    wobble = _smooth_noise(51, 210, 3)
    rings = .5 + .5 * np.sin((X * .32 + wobble * 26 + shift + 5 * np.sin((Y + shift) / 95)) * 1.35)
    fiber = np.asarray(Image.fromarray(rng.random((24, SCREEN)).astype("float32")).resize((SCREEN, SCREEN), Image.BICUBIC))
    seam = np.clip(np.minimum(X % 80, 80 - X % 80) / 1.6, 0, 1)
    return mix(color2, color, np.clip((tone + .16 * rings ** 2 + .14 * (fiber - .5)) * seam, 0, 1)[..., None])


STYLES = {
    "sunburst": _sunburst, "solid": _solid, "gradient": _gradient, "vinyl": _vinyl,
    "guilloche": _guilloche, "carbon": _carbon, "honeycomb": _honeycomb,
    "dots": _dots, "stars": _stars, "brushed": _brushed, "clous": _clous,
    "geneva": _geneva, "waves": _waves, "marble": _marble, "nebula": _nebula,
    "topographic": _topographic, "mosaic": _mosaic, "sunset": _sunset, "wood": _wood,
}


@functools.lru_cache(maxsize=32)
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
    if style == "sector":
        for radius in (236, 206):
            d.ellipse([(CENTER - radius) * k, (CENTER - radius) * k, (CENTER + radius) * k, (CENTER + radius) * k], outline=ink, width=round(1.4 * k))
    font = ImageFont.truetype(str(FONTS / "rajdhani.ttf"), 17 * k) if style == "numbers" else None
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
        elif style == "diver":
            if i == 0:
                d.polygon([point(236, -.062), point(236, .062), point(208, 0)], fill=ink)
            elif i % 15 == 0:
                d.line([point(236, angle), point(210, angle)], fill=ink, width=9 * k)
            elif is_hour:
                x, y = point(222, angle)
                d.ellipse((x - 8 * k, y - 8 * k, x + 8 * k, y + 8 * k), fill=ink)
            else:
                d.line([point(239, angle), point(233, angle)], fill=ink, width=2 * k)
        elif style == "numbers":
            if is_hour:
                x, y = point(227, angle)
                d.text((x, y), f"{i or 60:02d}", font=font, fill=ink, anchor="mm")
            else:
                d.line([point(236, angle), point(228, angle)], fill=ink, width=2 * k)
        elif style == "sector":
            d.line([point(236, angle), point(206 if is_hour else 228, angle)], fill=ink, width=(4 if is_hour else 1) * k)
        elif style == "triangles" and is_hour:
            half, tip = (.052, 204) if i % 15 == 0 else (.034, 216)
            d.polygon([point(238, angle - half), point(238, angle + half), point(tip, angle)], fill=ink)
        elif style == "segments" and is_hour:
            middle = i * 6 - 90
            box = [(CENTER - 236) * k, (CENTER - 236) * k, (CENTER + 236) * k, (CENTER + 236) * k]
            d.arc(box, middle - 12.5, middle + 12.5, fill=ink, width=(10 if i % 15 == 0 else 5) * k)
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
