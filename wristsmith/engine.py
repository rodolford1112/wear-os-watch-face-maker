"""Puts it all together: from the settings to the finished layers of a dial."""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import art, backgrounds, hands, lettering, widgets
from .colors import CENTER, DIAGONAL, SCREEN, X, brighten, from_hsv, hex_rgb, mix, to_hsv, rgb8

FRAMES = 8  # color poses of the holo effect
SPOT_SIDE = 1000  # the mask is larger than the screen so it can move
# What the pictures show in place of live date.
SAMPLE = {"date": "WED 8", "battery": "87%", "steps": "6241"}
ROMAN = ("XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI")


@dataclass
class Dial:
    cfg: dict
    frames: list[Image.Image]
    lit: Image.Image | None = None
    lit_background: Image.Image | None = None
    spot: Image.Image | None = None
    digits: dict[str, Image.Image] = field(default_factory=dict)
    hands: dict[str, hands.Hand] = field(default_factory=dict)
    cap: Image.Image | None = None
    widgets: list[widgets.Widget] = field(default_factory=list)
    boxes: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)  # center and size of what can be dragged

    @property
    def digital(self) -> bool:
        return self.cfg["time"]["type"] != "hands"

    @property
    def analog(self) -> bool:
        return self.cfg["time"]["type"] != "digital"

    def pills(self) -> list[tuple[str, int, int]]:
        """(kind, x, width) of each piece of information, centered on screen."""
        op = self.cfg["info"]
        items = [(kind, width) for kind, width in (("date", 78), ("battery", 78), ("steps", 112)) if op[kind]]
        x = round(op["x"] - (sum(l for _, l in items) + op["gap"] * (len(items) - 1)) / 2)
        out = []
        for kind, width in items:
            out.append((kind, x, width))
            x += width + op["gap"]
        return out


def _to_rgb(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB")).astype(float) / 255


def _to_image(rgb: np.ndarray, alpha: np.ndarray | None = None) -> Image.Image:
    data = rgb if alpha is None else np.dstack([rgb, alpha])
    return Image.fromarray((np.clip(data, 0, 1) * 255).astype("uint8"), "RGB" if alpha is None else "RGBA")


def _make_disc(op: dict) -> Image.Image:
    """A rimmed glass disc that keeps the numeral readable over busy artwork."""
    q, radius = 4, op["disc_radius"]
    side = (radius + 8) * 2 * q
    y, x = np.mgrid[0:side, 0:side] - side / 2 + 0.5
    d = np.hypot(x, y) / q
    light = np.clip(-(x + y) / (1.42 * radius * q), -1, 1)[..., None]
    glass = np.array([.118, .110, .102]) * (1 + .25 * light) if op["disc"] == "dark" else \
        np.array([.60, .84, .84]) * (1.05 + .10 * light - .15 * (d / radius)[..., None])
    rim = hex_rgb(op["disc_color"]) * (1 + .28 * light)
    groove = hex_rgb(op["disc_color"]) * .15

    def within(limit):
        return np.clip((limit - d) * 1.2 + .5, 0, 1)[..., None]

    rgb = mix(mix(mix(groove, rim, within(radius)), groove, within(radius - 3)), glass, within(radius - 4))
    alpha = np.maximum(within(radius + 1.2), .45 * np.clip((radius + 7 - d) / 6, 0, 1)[..., None])
    return _to_image(rgb, alpha).resize((side // q, side // q), Image.LANCZOS)


def _numerals(op: dict, boxes: dict) -> Image.Image | None:
    if op["show"] == "none":
        return None
    layer = Image.new("RGBA", (SCREEN, SCREEN))
    plate = _make_disc(op) if op["disc"] != "none" else None
    for i in range(0, 12, 3 if op["which"] == "quarters" else 1):
        hour = i or 12
        angle = np.pi * i / 6
        center = (CENTER + op["distance"] * np.sin(angle), CENTER - op["distance"] * np.cos(angle))
        x, y = op["positions"].get(str(hour), center)
        numeral = lettering.write(ROMAN[i] if op["show"] == "roman" else str(hour), op, shift=i * 0.057)
        if plate:
            layer.alpha_composite(*_placed(plate, x, y))
            scale = 2 * (op["disc_radius"] - 4.5) / (np.hypot(*numeral.size) * .93)
            numeral = art.resize_rgba(numeral, (round(numeral.width * scale), round(numeral.height * scale)))
        elif numeral.width > op["max_width"]:
            squeeze = op["max_width"] / numeral.width
            numeral = art.resize_rgba(numeral, (op["max_width"], round(numeral.height * max(squeeze, .8))))
        layer.alpha_composite(*_placed(numeral, x, y))
        side = 2 * op["disc_radius"] if plate else 0
        boxes[f"numerals.{hour}"] = (float(x), float(y), max(side, numeral.width), max(side, numeral.height))
    return layer


def _placed(image: Image.Image, x: float, y: float):
    """alpha_composite arguments for an image centered on (x, y), cropping what falls off screen."""
    x, y = round(x - image.width / 2), round(y - image.height / 2)
    visible = (max(0, -x), max(0, -y), min(image.width, SCREEN - x), min(image.height, SCREEN - y))
    if visible[0] >= visible[2] or visible[1] >= visible[3]:
        return Image.new("RGBA", (1, 1)), (0, 0)
    return image.crop(visible), (max(0, x), max(0, y))


def _holo(rgb: np.ndarray, pose: float, op: dict) -> np.ndarray:
    """Strong colors go around the whole wheel, weak ones sway, and bright areas get a rainbow."""
    hue, saturation, value = to_hsv(rgb)
    strong = np.clip((saturation - .45) / .3, 0, 1)
    sway = op["holo_neutrals"] * np.sin(2 * np.pi * (pose + DIAGONAL * 1.5))
    base = from_hsv(hue + strong * pose + (1 - strong) * sway, np.clip(saturation * 1.12, 0, 1), np.clip(value * 1.08, 0, 1))
    rainbow = from_hsv(DIAGONAL * 2 + pose + .05 * np.sin(X / 23), .75, np.ones_like(value))
    pale = np.clip((value - .38) / .4, 0, 1)
    band = .5 + .5 * np.cos(2 * np.pi * (DIAGONAL * 2 - pose))
    weight = (pale * (1 - .75 * strong) * (.12 + .38 * band) * op["holo_rainbow"])[..., None]
    return base * (1 - weight) + (base * .35 + rainbow * .75) * weight


def _spot(size: int) -> Image.Image:
    y, x = np.mgrid[0:SPOT_SIDE, 0:SPOT_SIDE]
    d = np.hypot(x - SPOT_SIDE / 2, y - SPOT_SIDE / 2)
    alpha = np.exp(-(d / size) ** 2) * np.clip((SPOT_SIDE / 2 - d) / 60, 0, 1)
    return _to_image(np.ones((SPOT_SIDE, SPOT_SIDE, 3)), alpha)


def build(cfg: dict) -> Dial:
    # Moving a widget must not paint the artwork again, so the finished scene is kept for a while.
    parts = {name: cfg[name] for name in ("art", "background", "light", "numerals")}
    files = [Path(f) for f in (cfg["art"]["file"], cfg["background"]["image"], cfg["numerals"]["font"]) if f and Path(f).is_file()]
    dial = _scene(json.dumps(parts), tuple((str(f), f.stat().st_mtime_ns) for f in files))
    dial = replace(dial, cfg=cfg, boxes=dict(dial.boxes), digits={}, hands={}, cap=None)
    if dial.digital:
        dial.digits = lettering.digits(cfg["time"])
    if dial.analog:
        dial.hands = hands.prepare(cfg["hands"])
        dial.cap = hands.cap(cfg["hands"])
    dial.widgets = [widgets.prepare(w, i) for i, w in enumerate(cfg["widgets"])]
    if dial.digital:
        dial.boxes["time"] = (cfg["time"]["x"], cfg["time"]["y"], sum(dial.digits[c].width for c in "00:00"), dial.digits["0"].height)
    if pills := dial.pills():
        dial.boxes["info"] = (cfg["info"]["x"], cfg["info"]["y"], pills[-1][1] + pills[-1][2] - pills[0][1], 30)
    for i, w in enumerate(dial.widgets):
        dial.boxes[f"widgets.{i}"] = (w.cfg["x"], w.cfg["y"], *w.size)
    return dial


@functools.lru_cache(maxsize=3)
def _scene(parts: str, _files: tuple) -> Dial:
    """Background, artwork, numerals and light. The files are only there to notice when one changes."""
    cfg = json.loads(parts)
    light, boxes = cfg["light"], {}
    scene = backgrounds.prepare(cfg["background"])
    figure = art.prepare(cfg["art"])
    coverage = np.zeros((SCREEN, SCREEN))
    if figure:
        scene.alpha_composite(art.shadow(figure, cfg["art"]["shadow"]))
        scene.alpha_composite(figure)
        coverage = np.asarray(figure.getchannel("A")) / 255
        if area := figure.getchannel("A").point(lambda a: 255 * (a > 20)).getbbox():
            left, top, right, bottom = area
            boxes["art"] = ((left + right) / 2, (top + bottom) / 2, right - left, bottom - top)
    numerals = _numerals(cfg["numerals"], boxes)
    if numerals:
        scene.alpha_composite(numerals)
        coverage = np.maximum(coverage, np.asarray(numerals.getchannel("A")) / 255)
    rgb = _to_rgb(scene)

    if light["effect"] == "holo":
        dial = Dial(cfg, [_to_image(_holo(rgb, i / FRAMES, light)) for i in range(FRAMES)])
    elif light["effect"] == "soft":
        dial = _with_soft_light(cfg, rgb, coverage)
    else:
        dial = Dial(cfg, [_to_image(rgb)])

    dial.boxes = boxes
    return dial


def _with_soft_light(cfg: dict, rgb: np.ndarray, coverage: np.ndarray) -> Dial:
    """The scene sits in the shade; the same scene, lit, shows through a soft moving mask."""
    light = cfg["light"]
    lit = brighten(rgb, light["strength"])
    lit = np.clip(lit + hex_rgb(light["color"]) * .10 * rgb.max(-1, keepdims=True), 0, 1)
    if light["on_background"] == "together":
        coverage = np.ones_like(coverage)
    dim = rgb * light["shade"]
    if light["on_background"] == "still":
        dim = mix(rgb, dim, coverage[..., None])
    dial = Dial(cfg, [_to_image(dim)], spot=_spot(light["size"]))
    dial.lit = _to_image(lit, coverage)
    if light["on_background"] == "opposite" and coverage.min() < 1:
        dial.lit_background = _to_image(lit, 1 - coverage)
    return dial


def holo_pose(angle: float) -> float:
    """Goes back and forth every 180 degrees. The XML asks the watch for the same calculation."""
    return (1 - abs(2 * ((angle + 90) / 360 % 1) - 1)) * FRAMES


def offset(op: dict, tilt: tuple[float, float]) -> tuple[float, float]:
    limit = op["travel"]
    return tuple(float(np.clip(v / op["max_tilt"], -1, 1) * limit) for v in tilt)


def snapshot(m: Dial, clock=(10, 8, 32), tilt=(-12.0, -14.0), angle=30.0) -> Image.Image:
    """Draw the dial at rest, cut to a circle. Used for thumbnails and tests."""
    if m.cfg["light"]["effect"] == "holo":
        pose = min(holo_pose(angle), FRAMES - 1e-6)
        canvas = Image.blend(m.frames[int(pose)], m.frames[(int(pose) + 1) % FRAMES], pose % 1).convert("RGBA")
    else:
        canvas = m.frames[0].convert("RGBA")
    dx, dy = offset(m.cfg["light"], tilt)
    for layer, side in ((m.lit_background, -1), (m.lit, 1)):
        if layer:
            mask = Image.new("L", (SCREEN, SCREEN))
            corner = CENTER - SPOT_SIDE / 2
            mask.paste(m.spot.getchannel("A"), (round(corner + side * dx), round(corner + side * dy)))
            alpha = np.asarray(mask) / 255 * np.asarray(layer.getchannel("A"))
            canvas.paste(layer, (0, 0), Image.fromarray(alpha.astype("uint8")))
    _draw_info(m, canvas)
    for w in m.widgets:
        widgets.draw(w, canvas)
    if m.digital:
        _draw_digital(m, canvas, f"{clock[0]:02d}:{clock[1]:02d}")
    if m.analog:
        _draw_hands(m, canvas, clock)
    plate = Image.new("L", (SCREEN * 2, SCREEN * 2))
    ImageDraw.Draw(plate).ellipse((0, 0, SCREEN * 2 - 1, SCREEN * 2 - 1), fill=255)
    canvas.putalpha(plate.resize((SCREEN, SCREEN), Image.LANCZOS))
    return canvas


def _draw_info(m: Dial, canvas: Image.Image) -> None:
    op = m.cfg["info"]
    font = lettering.ImageFont.truetype(str(lettering.FONTS / "rajdhani.ttf"), 21)
    for kind, x, width in m.pills():
        layer = Image.new("RGBA", canvas.size)
        d = ImageDraw.Draw(layer)
        box = (x, op["y"] - 15, x + width, op["y"] + 15)
        d.rounded_rectangle(box, 15, fill=rgb8(op["background"]) + (round(op["opacity"] * 255),))
        d.text((x + width / 2, op["y"]), f'{SAMPLE[kind]} {op["steps_text"]}'.strip() if kind == "steps" else SAMPLE[kind], font=font, fill=rgb8(op["color"]), anchor="mm")
        canvas.alpha_composite(layer)


def _draw_digital(m: Dial, canvas: Image.Image, clock: str) -> None:
    x = m.cfg["time"]["x"] - sum(m.digits[c].width for c in clock) / 2
    for char in clock:
        image = m.digits[char]
        canvas.alpha_composite(*_placed(image, x + image.width / 2, m.cfg["time"]["y"]))
        x += image.width


def _draw_hands(m: Dial, canvas: Image.Image, clock) -> None:
    h, minute, s = clock
    angles = {"hour": h % 12 * 30 + minute / 2, "minute": minute * 6 + s / 10, "second": s * 6}
    for name, hand in m.hands.items():
        layer = Image.new("RGBA", canvas.size)
        image = hand.image
        layer.paste(image, (round(CENTER - image.width / 2), round(CENTER - hand.pivot)))
        canvas.alpha_composite(layer.rotate(-angles[name], Image.BICUBIC))
    canvas.alpha_composite(m.cap, (round(CENTER) - 17, round(CENTER) - 17))
