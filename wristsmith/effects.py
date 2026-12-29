"""Effects laid over the dial: reflections that follow the wrist, weather, sparks and so on.

Each kind paints a few pictures and says how they move (see motion.py). To create
one, write a function with the decorator below.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .art import FONTS
from .colors import SCREEN, from_hsv, hex_rgb, mix, rgb8, to_hsv
from .motion import cycles, sprite, sway, turn
from .options import Option, _choice, _color, _num, check_items

MAX_EFFECTS = 5
MIDDLE = SCREEN / 2


@dataclass(frozen=True)
class Kind:
    paint: Callable[[dict], tuple[dict, list]]
    usual: dict[str, Any]
    uses: tuple[str, ...]  # options that change something


KINDS: dict[str, Kind] = {}


def effect(*uses: str, **usual):
    def register(func):
        KINDS[func.__name__.lstrip("_")] = Kind(func, usual, uses)
        return func
    return register


# ---- tools ----

def _grid(width: int, height: int):
    y, x = np.mgrid[0:height, 0:width].astype(float)
    return x - (width - 1) / 2, y - (height - 1) / 2


def _picture(color, alpha: np.ndarray) -> Image.Image:
    rgb = np.broadcast_to(hex_rgb(color) if isinstance(color, str) else color, (*alpha.shape, 3))
    return Image.fromarray((np.clip(np.dstack([rgb, alpha]), 0, 1) * 255).astype("uint8"), "RGBA")


def _bell(v: np.ndarray, width: float) -> np.ndarray:
    return np.exp(-(v / width) ** 2)


def _soft_disc(radius: float, color: str, strength: float, power: float = 2.0) -> Image.Image:
    side = round(radius) * 2
    x, y = _grid(side, side)
    return _picture(color, strength * np.clip(1 - np.hypot(x, y) / radius, 0, 1) ** power)


def _scatter(width: int, height: int, points, shape) -> np.ndarray:
    """Many small shapes. What leaves by the bottom comes back at the top, so the picture can scroll forever."""
    out = np.zeros((height, width))
    for px, py, radius, strength in points:
        reach = int(radius * 3) + 3
        rows, cols = np.arange(int(py) - reach, int(py) + reach + 1), np.arange(max(0, int(px) - reach), min(width, int(px) + reach + 1))
        dy, dx = np.meshgrid(rows - py, cols - px, indexing="ij")
        spot = np.ix_(rows % height, cols)
        out[spot] = np.maximum(out[spot], strength * np.clip(shape(dx, dy, radius), 0, 1))
    return out


def _random_points(seed: int, count: int, width: int, height: int, radii, strengths=(.5, 1)):
    rng = np.random.default_rng(seed)
    return list(zip(rng.uniform(0, width, count), rng.uniform(0, height, count), rng.uniform(*radii, count), rng.uniform(*strengths, count)))


def _scroll(name: str, image: Image.Image, per_minute: int, up: bool = False, drift: int = 0) -> list[dict]:
    """The same picture twice, one after the other."""
    out = []
    for i in range(2):
        s = sprite(name, image, MIDDLE, MIDDLE, dx=f"{drift} * tx" if drift else "")
        height = image.height
        s["move"]["y"] = f"{height * i} - {height} * {turn(per_minute)}" if up else f"{height} * {turn(per_minute)} - {height * i}"
        out.append(s)
    return out


def _star(dx, dy, radius):
    """A four-pointed sparkle."""
    cross = np.exp(-np.abs(dx) / (radius * .9)) * np.exp(-(dy / (radius * .16 + .3)) ** 2)
    cross = np.maximum(cross, np.exp(-np.abs(dy) / (radius * .9)) * np.exp(-(dx / (radius * .16 + .3)) ** 2))
    return np.maximum(cross, 1.2 * np.exp(-(dx ** 2 + dy ** 2) / (radius * .38 + .3) ** 2))


def _dot(dx, dy, radius):
    return np.clip(radius - np.hypot(dx, dy) + .5, 0, 1)


def _clouds(seed: int, width: int, height: int, cell: float) -> np.ndarray:
    """Noise that repeats sideways without a seam."""
    rng, total = np.random.default_rng(seed), np.zeros((height, width))
    for i in range(4):
        across, down = max(2, round(width / cell * 2 ** i)), max(2, round(height / cell * 2 ** i))
        grid = np.tile(rng.random((down, across)), 3).astype("float32")
        whole = Image.fromarray(grid).resize((width * 3, height), Image.BICUBIC)
        total += np.asarray(whole)[:, width:2 * width] / 2 ** i
    return (total - total.min()) / np.ptp(total)


# ---- they follow the wrist ----

@effect("color", "size", "angle", color="#ffffff", opacity=.42, angle=24)
def _glare(w):
    """Two bands of light crossing the glass."""
    width = round(230 * w["size"])
    x, y = _grid(width, 760)
    u = x / w["size"]
    band = np.clip((46 - np.abs(u + 26)) / 7, 0, 1) * (.75 - .25 * u / 60) + .7 * np.clip((9 - np.abs(u - 52)) / 5, 0, 1)
    image = _picture(w["color"], w["opacity"] * band * (.35 + .65 * _bell(y, 260)))
    return {"band": image}, [sprite("band", image, MIDDLE, MIDDLE, w["angle"], dx="250 * tx", dy="70 * ty")]


@effect("color", "size", "x", "y", color="#ffffff", opacity=.34, x=168, y=146)
def _window(w):
    """A window reflected on a domed crystal."""
    side, k = round(170 * w["size"]), 3
    big = Image.new("L", (side * k, side * k))
    d = ImageDraw.Draw(big)

    def bent(u, v):  # the dome curves straight lines
        r = 1 - .16 * (u * u + v * v)
        c, s = .97, .24
        u, v = u * r, v * r
        return (side / 2 + (u * c + v * s) * side * .47) * k, (side / 2 + (-u * s + v * c) * side * .47) * k

    for left, right in ((-.85, -.06), (.06, .85)):
        for top, bottom in ((-.85, -.06), (.06, .85)):
            steps = np.linspace(0, 1, 9)
            edge = [(left + (right - left) * v, top) for v in steps] + [(right, top + (bottom - top) * v) for v in steps] \
                + [(right - (right - left) * v, bottom) for v in steps] + [(left, bottom - (bottom - top) * v) for v in steps]
            d.polygon([bent(u, v) for u, v in edge], fill=255)
    x, y = _grid(side, side)
    alpha = np.asarray(big.resize((side, side), Image.LANCZOS)) / 255 * np.clip(.62 - (x + y) / side * .55, .12, 1)
    image = _picture(w["color"], w["opacity"] * alpha)
    return {"panes": image}, [sprite("panes", image, w["x"], w["y"], dx="-26 * tx", dy="-26 * ty")]


@effect("color", "size", color="#ffffff", opacity=.5)
def _sheen(w):
    """The bow tie of light on polished metal."""
    x, y = _grid(SCREEN, SCREEN)
    lobe = np.abs(np.cos(np.arctan2(y, x) - .9)) ** (26 / w["size"])
    image = _picture(w["color"], w["opacity"] * lobe * np.clip(np.hypot(x, y) / 110, 0, 1) ** .7)
    return {"metal": image}, [sprite("metal", image, MIDDLE, MIDDLE, angle="95 * tx + 45 * ty")]


@effect("color", "size", color="#ffffff", opacity=.9)
def _rim(w):
    """A gleam that runs along the edge of the screen."""
    x, y = _grid(SCREEN, SCREEN)
    r, a = np.hypot(x, y), np.arctan2(y, x)
    ring = _bell(r - 231, 5 * w["size"]) + .35 * _bell(r - 226, 16 * w["size"])
    lobe = np.clip(np.cos(a + 2.2), 0, 1) ** 5 + .45 * np.clip(np.cos(a + 2.2 - np.pi), 0, 1) ** 12
    image = _picture(w["color"], w["opacity"] * ring * lobe)
    return {"edge": image}, [sprite("edge", image, MIDDLE, MIDDLE, angle="150 * tx + 80 * ty")]


@effect("color", "size", color="#ffd9a0", opacity=.75)
def _flare(w):
    """The ghosts of a bright light inside a lens."""
    images, sprites = {}, []
    base = to_hsv(hex_rgb(w["color"])[None])[0][0]
    x, y = _grid(300, 300)
    r = np.hypot(x, y)
    rays = np.clip(np.cos(np.arctan2(y, x) * 7 + .5), 0, 1) ** 6 * _bell(r, 70) * .45
    images["sun"] = _picture(mix(hex_rgb(w["color"]), 1, _bell(r, 34)[..., None]), w["opacity"] * np.clip(_bell(r, 26) + .38 * _bell(r, 80) + rays, 0, 1))
    images["streak"] = _picture(w["color"], w["opacity"] * .6 * _bell(_grid(480, 20)[1], 2.2) * _bell(_grid(480, 20)[0], 130))
    places = [("sun", 1), ("streak", 1)]
    for i, (factor, radius, hue, ring) in enumerate(((.45, 13, .10, 0), (-.30, 24, .45, 1), (-.62, 10, -.12, 0), (-1.05, 46, .55, 1), (-1.4, 20, .3, 0))):
        side = 2 * round(radius * w["size"]) + 6
        gx, gy = _grid(side, side)
        d = np.hypot(gx, gy) / (radius * w["size"])
        alpha = np.clip((1 - d) * 9, 0, 1) * (.10 + .42 * d ** 5 if ring else .30)
        images[f"ghost_{i}"] = _picture(from_hsv(np.full(d.shape, base + hue), .55, np.ones_like(d)), w["opacity"] * alpha)
        places.append((f"ghost_{i}", factor))
    for name, factor in places:
        sprites.append(sprite(name, images[name], MIDDLE, MIDDLE, dx=f"{170 * factor:.0f} * tx", dy=f"{170 * factor:.0f} * ty"))
    return images, sprites


@effect("color", "size", "x", "y", color="#58b4ff", opacity=.75)
def _glow(w):
    """A pool of colored light."""
    image = _soft_disc(200 * w["size"], w["color"], w["opacity"], 1.7)
    return {"pool": image}, [sprite("pool", image, w["x"], w["y"], dx="150 * tx", dy="150 * ty")]


@effect("size", "angle", opacity=.42, angle=28)
def _prism(w):
    """A rainbow, as a bevel throws on a table."""
    width = round(260 * w["size"])
    x, y = _grid(width, 760)
    u = x / width + .5
    alpha = np.clip(np.minimum(u, 1 - u) * 5, 0, 1) * (.3 + .7 * _bell(y, 250))
    image = _picture(from_hsv(u * .84, .72, np.ones_like(u)), w["opacity"] * alpha)
    return {"rainbow": image}, [sprite("rainbow", image, MIDDLE, MIDDLE, w["angle"], dx="260 * tx", dy="90 * ty")]


@effect("size", opacity=.34)
def _oil(w):
    """The colors of oil on water, turning with the wrist."""
    side = 600
    x, y = _grid(side, side)
    k = 1 / w["size"]
    field = np.sin(x * k / 58 + 1.6 * np.sin(y * k / 71)) + np.sin(y * k / 49 + 1.4 * np.sin(x * k / 83 + 1)) + np.hypot(x, y) * k / 95
    image = _picture(from_hsv(field * .42, .52, np.ones_like(field)), w["opacity"] * (.45 + .55 * np.sin(field * 2.1) ** 2))
    return {"film": image}, [sprite("film", image, MIDDLE, MIDDLE, angle="50 * tx", dy="46 * ty")]


@effect("color", "size", color="#fff0c0", opacity=.95, on="artwork")
def _glitter(w):
    """Flakes that flash when they face you."""
    images, sprites = {}, []
    for i in range(3):
        points = _random_points(60 + i, 150, SCREEN, SCREEN, (2.2 * w["size"], 8 * w["size"]), (.6, 1))
        images[f"flakes_{i}"] = _picture(w["color"], w["opacity"] * _scatter(SCREEN, SCREEN, points, _star))
        sprites.append(sprite(f"flakes_{i}", images[f"flakes_{i}"], MIDDLE, MIDDLE,
                              alpha=f"clamp(0.35 + 1.1 * sin(9 * tx + 7 * ty + {i * 2.1:.1f}), 0, 1)"))
    return images, sprites


# ---- they move by themselves ----

@effect("color", "size", "angle", "speed", color="#ffffff", opacity=.6, angle=24, on="artwork")
def _shine(w):
    """A band of light that sweeps by now and then."""
    width = round(150 * w["size"])
    x, y = _grid(width, 760)
    image = _picture(w["color"], w["opacity"] * _bell(x, width / 5) * np.clip((width / 2 - np.abs(x)) / 12, 0, 1))
    return {"band": image}, [sprite("band", image, -170, MIDDLE, w["angle"], dx=f"820 * clamp({turn(cycles(12, w['speed']))} * 3.2, 0, 1)")]


@effect("color", "size", "x", "y", "speed", color="#ff4f5e", opacity=.85)
def _pulse(w):
    """A glow that breathes."""
    image, rate = _soft_disc(170 * w["size"], w["color"], w["opacity"], 1.8), cycles(24, w["speed"])
    return {"heart": image}, [sprite("heart", image, w["x"], w["y"], scale=f"1 + 0.16 * {sway(rate)}", alpha=f"0.65 + 0.35 * {sway(rate)}")]


@effect("color", "size", "speed", color="#3dffa8", opacity=.6)
def _aurora(w):
    """Curtains of light in the polar sky."""
    images, sprites = {}, []
    x, y = _grid(660, SCREEN)
    hue = to_hsv(hex_rgb(w["color"])[None])[0][0]
    for i in range(2):
        fold = 40 * np.sin(x / 82 + i * 2.2) + 18 * np.sin(x / 31 + i)
        above = (fold + 60 - 90 * i - y) / (190 * w["size"])
        rays = .55 + .45 * np.sin(x / 9 + 3 * np.sin(x / 47 + i)) * np.sin(x / 23 + i * 4)
        alpha = np.where(above > 0, np.clip(1 - above, 0, 1) ** 1.6, _bell(above, .07)) * rays
        images[f"curtain_{i}"] = _picture(from_hsv(hue + .30 * np.clip(above, 0, 1) + .06 * i, .75, np.ones_like(x)), w["opacity"] * alpha)
        rate = cycles(3 + i, w["speed"])
        sprites.append(sprite(f"curtain_{i}", images[f"curtain_{i}"], MIDDLE, MIDDLE,
                              dx=f"{70 - 130 * i} * {sway(rate, i)}", alpha=f"0.7 + 0.3 * {sway(cycles(7 + 4 * i, w['speed']), i * 2)}"))
    return images, sprites


@effect("color", "size", "x", "y", "speed", color="#4dff88", opacity=.7)
def _radar(w):
    """A beam that sweeps around, with its rings."""
    side = round(SCREEN * w["size"])
    x, y = _grid(side, side)
    r = np.hypot(x, y) / (side / 2)
    behind = (-np.arctan2(x, -y) / (2 * np.pi)) % 1
    edge = np.clip((1 - r) * side / 4, 0, 1)
    beam = np.clip(1 - behind / .30, 0, 1) ** 1.8 * .8 + _bell(behind * r * side * 3, 5)
    rings = sum(_bell((r - v) * side / 2, 1.1) for v in (.33, .66, .985)) + _bell(x, .9) + _bell(y, .9)
    images = {"rings": _picture(w["color"], w["opacity"] * .38 * np.clip(rings, 0, 1) * edge), "beam": _picture(w["color"], w["opacity"] * beam * edge)}
    return images, [sprite("rings", images["rings"], w["x"], w["y"]),
                    sprite("beam", images["beam"], w["x"], w["y"], angle=f"360 * {turn(cycles(15, w['speed']))}")]


def _weather(w, layers, shape, up=False):
    images, sprites = {}, []
    for i, (count, radii, rate, strengths, drift) in enumerate(layers):
        points = _random_points(80 + i, count, 540, SCREEN, tuple(r * w["size"] for r in radii), strengths)
        images[f"fall_{i}"] = _picture(w["color"], w["opacity"] * _scatter(540, SCREEN, points, shape))
        sprites += _scroll(f"fall_{i}", images[f"fall_{i}"], cycles(rate, w["speed"]), up, drift)
    return images, sprites


@effect("color", "size", "speed", color="#ffffff", opacity=.9)
def _snow(w):
    """Flakes at two distances; the wrist is the wind."""
    return _weather(w, ((130, (1.2, 2.4), 5, (.45, .8), 12), (60, (2.8, 5.6), 9, (.7, 1), 28)),
                    lambda dx, dy, r: np.clip(1.25 - np.hypot(dx, dy) / r, 0, 1))


@effect("color", "size", "speed", color="#a8d4ff", opacity=.6)
def _rain(w):
    """Streaks falling fast."""
    def streak(dx, dy, r):
        return _bell(dx, .55 + r * .05) * np.clip((dy + 2.6 * r) / (4 * r), 0, 1) * (np.abs(dy) < 2.6 * r)
    return _weather(w, ((85, (5, 9), 50, (.3, .6), 8), (45, (10, 17), 75, (.6, 1), 18)), streak)


@effect("color", "size", "speed", color="#ff8a30", opacity=1.0)
def _embers(w):
    """Sparks rising from a fire."""
    def spark(dx, dy, r):
        d = np.hypot(dx, dy)
        return np.clip(1.4 * _bell(d, r * .55 + .3) + .35 * _bell(d, r * 1.7), 0, 1)
    return _weather(w, ((60, (1.2, 2.4), 6, (.5, .9), 14), (34, (2.2, 4.4), 10, (.7, 1), 30)), spark, up=True)


@effect("color", "size", "speed", color="#bfeaff", opacity=.7)
def _bubbles(w):
    """Bubbles going up."""
    def bubble(dx, dy, r):
        d = np.hypot(dx, dy)
        return _bell(d - r, .9) + np.where(d < r, .10, 0) + .9 * _bell(np.hypot(dx + r * .4, dy + r * .4), r * .2 + .4)
    return _weather(w, ((26, (2, 5), 5, (.5, .9), 10), (12, (7, 15), 8, (.6, 1), 26)), bubble, up=True)


@effect("color", "size", "speed", color="#ffffff", opacity=.95, on="background")
def _twinkle(w):
    """Stars that come and go."""
    images, sprites = {}, []
    for i in range(3):
        points = _random_points(90 + i, 34, SCREEN, SCREEN, (1.4 * w["size"], 6 * w["size"]), (.5, 1))
        images[f"stars_{i}"] = _picture(w["color"], w["opacity"] * _scatter(SCREEN, SCREEN, points, _star))
        sprites.append(sprite(f"stars_{i}", images[f"stars_{i}"], MIDDLE, MIDDLE, alpha=f"0.5 + 0.5 * {sway(cycles(13 + 4 * i, w['speed']), i * 2.1)}"))
    return images, sprites


@effect("color", "size", "speed", color="#dfe6f0", opacity=.55)
def _fog(w):
    """Mist drifting across the dial."""
    images, sprites = {}, []
    for i in range(2):
        cloud = np.clip((_clouds(33 + i, 520, SCREEN, 190 * w["size"]) - .38) * 1.8, 0, 1) ** 1.3
        images[f"mist_{i}"] = _picture(w["color"], w["opacity"] * cloud * (.8 - .25 * i))
        for copy in range(2):
            s = sprite(f"mist_{i}", images[f"mist_{i}"], MIDDLE, MIDDLE)
            step = f"520 * {turn(cycles(2 + i, w['speed']))}"
            s["move"]["x"] = f"{520 * copy - 20} - {step}" if i else f"{step} - {520 * copy + 20}"
            sprites.append(s)
    return images, sprites


@effect("color", "size", "speed", color="#e8ff6a", opacity=1.0)
def _fireflies(w):
    """Little lights wandering in the dark."""
    x, y = _grid(2 * round(34 * w["size"]), 2 * round(34 * w["size"]))
    d = np.hypot(x, y) / w["size"]
    image = _picture(mix(hex_rgb(w["color"]), 1, _bell(d, 3)[..., None]), w["opacity"] * np.clip(_bell(d, 4.2) + .5 * _bell(d, 13), 0, 1))
    rng, sprites = np.random.default_rng(5), []
    for i in range(8):
        a, reach = i * 2.4, 60 + 17 * i
        fx, fy, blink = (cycles(int(v), w["speed"]) for v in rng.integers((2, 2, 9), (5, 6, 17)))
        sprites.append(sprite("fly", image, MIDDLE + reach * np.cos(a), MIDDLE + reach * np.sin(a), dx=f"46 * {sway(fx, i)}",
                              dy=f"38 * {sway(fy, i * 1.7)}", alpha=f"clamp(0.5 + 0.9 * {sway(blink, i * 1.3)}, 0, 1)"))
    return {"fly": image}, sprites


@effect("color", "size", "speed", color="#36ff6b", opacity=.75, on="background")
def _matrix(w):
    """Columns of falling code."""
    step = max(9, round(17 * w["size"]))
    rows = SCREEN // step
    height, font = rows * step, ImageFont.truetype(str(FONTS / "rajdhani.ttf"), step)
    rng, images, sprites = np.random.default_rng(3), {}, []
    for i, rate in enumerate((9, 13, 17)):
        tile = Image.new("L", (SCREEN, height))
        d = ImageDraw.Draw(tile)
        for column in range(i, SCREEN // step + 1, 3):
            head, tail = rng.integers(rows), rng.integers(rows // 3, rows - 3)
            for back in range(tail):
                spot = (column * step + step / 2, ((head - back) % rows) * step + step / 2)
                d.text(spot, "0123456789ABCDEFXZ<>+*="[rng.integers(23)], font=font, fill=round(255 * (1 if back == 0 else .8 * (1 - back / tail))), anchor="mm")
        alpha = np.asarray(tile) / 255
        images[f"code_{i}"] = _picture(mix(hex_rgb(w["color"]), 1, np.clip((alpha - .85) * 6, 0, .8)[..., None]), w["opacity"] * alpha)
        pair = _scroll(f"code_{i}", images[f"code_{i}"], cycles(rate, w["speed"]))
        sprites += pair
        if height < SCREEN:  # a third copy fills the gap left by the rounding
            sprites.append({**pair[0], "move": {"y": f"{height} * {turn(cycles(rate, w['speed']))} + {height}"}})
    return images, sprites


@effect("color", "size", "speed", color="#d8fff0", opacity=.6)
def _scanlines(w):
    """An old television, with its rolling band."""
    step = max(2, round(4 * w["size"]))
    _, y = _grid(SCREEN, SCREEN)
    lines = _picture("#000000", w["opacity"] * .62 * (((y + MIDDLE) % step) < step / 2))
    _, v = _grid(SCREEN, 130)
    band = _picture(w["color"], w["opacity"] * .30 * _bell(v, 32))
    return {"lines": lines, "band": band}, [sprite("lines", lines, MIDDLE, MIDDLE),
                                            sprite("band", band, MIDDLE, -65, dy=f"610 * {turn(cycles(10, w['speed']))}")]


@effect("color", "size", "speed", color="#cfe0ff", opacity=1.0, on="background")
def _storm(w):
    """Lightning strikes from time to time."""
    images, sprites, rng, k = {}, [], np.random.default_rng(11), 2
    for i, start in enumerate((165, 325)):
        big = Image.new("L", (SCREEN * k, SCREEN * k))
        d = ImageDraw.Draw(big)

        def bolt(x, y, width, end):
            while y < end:
                nx, ny = x + rng.uniform(-24, 24) + (start - x) * .12, y + rng.uniform(14, 34)
                d.line([(x * k, y * k), (nx * k, ny * k)], fill=255, width=max(1, round(width * w["size"] * k)))
                if width > 2 and rng.random() < .22:
                    bolt(nx, ny, width * .4, ny + rng.uniform(50, 100))
                x, y = nx, ny

        bolt(start, -10, 4.2, 500)
        line = np.asarray(big.resize((SCREEN, SCREEN), Image.LANCZOS)) / 255
        halo = np.asarray(big.resize((SCREEN, SCREEN)).filter(ImageFilter.GaussianBlur(11))) / 255
        x, y = _grid(SCREEN, SCREEN)
        sky = .30 * _bell(np.hypot(x + MIDDLE - start, y + 200), 330)
        images[f"bolt_{i}"] = _picture(mix(hex_rgb(w["color"]), 1, line[..., None]), w["opacity"] * np.clip(line + 1.6 * halo + sky, 0, 1))
        clock = f"fract({cycles(5 + 2 * i, w['speed'])} * t / 60 + {.35 + .4 * i:.2f})"
        sprites.append(sprite(f"bolt_{i}", images[f"bolt_{i}"], MIDDLE, MIDDLE, alpha=f"clamp(1 - 13 * {clock}, 0, 1)"))
    return images, sprites


# ---- it stays put ----

@effect("color", "size", color="#000000", opacity=.85)
def _vignette(w):
    """Darkens the edge, so the eye goes to the center."""
    x, y = _grid(SCREEN, SCREEN)
    alpha = np.clip((np.hypot(x, y) / MIDDLE - .92 + .5 * w["size"]) / (.5 * w["size"] + .08), 0, 1) ** 2
    image = _picture(w["color"], w["opacity"] * alpha)
    return {"edge": image}, [sprite("edge", image, MIDDLE, MIDDLE)]


# ---- settings ----

GROUPS = {
    "They follow your wrist": ("glare", "window", "sheen", "rim", "flare", "glow", "prism", "oil", "glitter"),
    "They move by themselves": ("shine", "pulse", "aurora", "radar", "snow", "rain", "embers", "bubbles", "twinkle", "fog", "fireflies", "matrix", "scanlines", "storm"),
    "They stay put": ("vignette",),
}

# Combinations that already work well together.
SETS = {
    "trading_card": [{"kind": "oil", "on": "artwork", "opacity": .4}, {"kind": "glitter"}, {"kind": "glare", "place": "over"}],
    "domed_crystal": [{"kind": "vignette", "opacity": .6}, {"kind": "window", "place": "over"}, {"kind": "rim", "place": "over"}],
    "thunderstorm": [{"kind": "storm"}, {"kind": "fog", "on": "background", "opacity": .4}, {"kind": "rain"}],
    "campfire": [{"kind": "pulse", "color": "#ff6a1f", "y": 440, "size": 1.5, "speed": .75}, {"kind": "embers"}],
    "old_television": [{"kind": "scanlines", "place": "over"}, {"kind": "vignette", "place": "over"}],
    "northern_sky": [{"kind": "twinkle"}, {"kind": "aurora", "on": "background"}],
}

OPTIONS: tuple[Option, ...] = (
    _choice("kind", "glare", tuple(KINDS), "What the effect is."),
    _choice("on", "everything", ("everything", "artwork", "background"),
            "Where it shows. The artwork is the main picture, or the floating layer on top if there is one."),
    _choice("place", "under", ("under", "over"), "Under or over the hands and the digital time."),
    _color("color", "#ffffff", "Color of the effect."),
    _num("opacity", 0.5, 0.05, 1.0, "Strength of the effect."),
    _num("size", 1.0, 0.4, 2.0, "Size of its shapes."),
    _num("speed", 1.0, 0.25, 4.0, "Speed, for the effects that move by themselves."),
    _num("angle", 0, -90, 90, "Slant of the band of light, in degrees."),
    _num("x", 240, 0, SCREEN, "Horizontal center."),
    _num("y", 240, 0, SCREEN, "Vertical center."),
)


@dataclass
class Effect:
    cfg: dict
    images: dict[str, Image.Image]
    sprites: list[dict]


def defaults(kind: str) -> dict[str, Any]:
    return {**{o.name: o.default for o in OPTIONS}, **KINDS[kind].usual, "kind": kind}


def check(items: Any) -> list[dict[str, Any]]:
    from .i18n import UserError
    from .options import check_value

    def usual(item, where):
        if "kind" not in item:
            raise UserError("[{section}] needs a kind. Choose one of {choices}.", section=where, choices=", ".join(KINDS))
        return defaults(check_value(where, OPTIONS[0], item["kind"]))

    return check_items("effects", OPTIONS, items, MAX_EFFECTS, usual)


@functools.lru_cache(maxsize=32)
def _painted(settings: str) -> tuple[dict, list]:
    w = json.loads(settings)
    return KINDS[w["kind"]].paint(w)


def prepare(w: dict, number: int) -> Effect:
    uses = KINDS[w["kind"]].uses
    images, sprites = _painted(json.dumps({k: v for k, v in w.items() if k in ("kind", "opacity", *uses)}))
    prefix = f"effect_{number}_"
    return Effect(w, {prefix + name: image for name, image in images.items()}, [{**s, "resource": prefix + s["resource"]} for s in sprites])


def box(w: dict) -> tuple[float, float, float, float] | None:
    """What the editor lets people grab: only the effects that have a place of their own."""
    if "x" not in KINDS[w["kind"]].uses:
        return None
    side = {"window": 170, "glow": 200, "pulse": 200, "radar": 480}[w["kind"]] * w["size"]
    return w["x"], w["y"], side, side


def schema() -> dict:
    return {
        "kinds": {name: {"uses": k.uses, "defaults": defaults(name)} for name, k in KINDS.items()},
        "sets": {name: check(items) for name, items in SETS.items()},
        "groups": {title: list(names) for title, names in GROUPS.items()},
        "limit": MAX_EFFECTS,
    }
