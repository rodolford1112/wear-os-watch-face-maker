"""Pictures that move: small formulas understood by the watch, by the browser and by Python.

A formula is a text such as "240 + 20 * tx". It may use:
  tx, ty   tilt of the wrist, from -1 to 1
  t        seconds of the current minute, from 0 to 59.999
  sin, cos, abs, floor, fract, clamp
Whatever repeats must do so a whole number of times per minute, or it jumps when t returns to 0.
"""

from __future__ import annotations

import functools
import math
import re

import numpy as np
from PIL import Image

from .colors import SCREEN

TOOLS = {"sin": math.sin, "cos": math.cos, "abs": abs, "floor": math.floor, "fract": lambda v: v - math.floor(v),
         "clamp": lambda v, low, high: min(high, max(low, v)), "__builtins__": {}}


@functools.lru_cache(maxsize=512)
def _compiled(formula: str):
    return compile(formula, "formula", "eval")


def value(formula: str, tilt: tuple[float, float], t: float) -> float:
    return eval(_compiled(formula), TOOLS, {"tx": tilt[0], "ty": tilt[1], "t": t})


def cycles(per_minute: float, speed: float) -> int:
    return max(1, round(per_minute * speed))


def turn(per_minute: int) -> str:
    """Goes from 0 to 1 that many times per minute."""
    return f"fract({per_minute} * t / 60)"


def sway(per_minute: int, phase: float = 0) -> str:
    """Goes back and forth between -1 and 1."""
    return f"sin({2 * math.pi * per_minute / 60:.5f} * t + {phase:.2f})"


def for_watch(formula: str, light: dict) -> str:
    step = 1 / light["max_tilt"]
    x = f'clamp([ACCELEROMETER_ANGLE_X] * {-step if light["invert_x"] else step:.5f}, -1, 1)'
    y = f'clamp(([ACCELEROMETER_ANGLE_Y] - ({light["rest_tilt"]})) * {-step if light["invert_y"] else step:.5f}, -1, 1)'
    names = {"tx": x, "ty": y, "t": "[SECOND_MILLISECOND]"}
    return re.sub(r"\b(tx|ty|t)\b", lambda name: names[name[0]], formula)


def follows_clock(formula: str) -> bool:
    return bool(re.search(r"\bt\b", formula))


def sprite(resource: str, image: Image.Image, x: float, y: float, angle: float | str = 0, dx: str = "", dy: str = "", **move: str) -> dict:
    """A picture centered on (x, y). dx and dy are added to its place; angle, alpha (0 to 1) and scale replace the usual value."""
    left, top = round(x - image.width / 2), round(y - image.height / 2)
    for name, start, delta in (("x", left, dx), ("y", top, dy)):
        if delta:
            move[name] = f"{start} + {delta}"
    if isinstance(angle, str):
        move["angle"], angle = angle, 0
    return {"resource": resource, "x": left, "y": top, "width": image.width, "height": image.height, "angle": round(angle), "move": move}


def placed(image: Image.Image, x: float, y: float):
    """alpha_composite arguments for an image centered on (x, y), cropping what falls off screen."""
    x, y = round(x - image.width / 2), round(y - image.height / 2)
    visible = (max(0, -x), max(0, -y), min(image.width, SCREEN - x), min(image.height, SCREEN - y))
    if visible[0] >= visible[2] or visible[1] >= visible[3]:
        return Image.new("RGBA", (1, 1)), (0, 0)
    return image.crop(visible), (max(0, x), max(0, y))


def paint(canvas: Image.Image, s: dict, image: Image.Image, tilt: tuple[float, float], t: float) -> None:
    now = {name: value(formula, tilt, t) for name, formula in s["move"].items()}
    alpha, scale, angle = min(1, max(0, now.get("alpha", 1))), now.get("scale", 1), now.get("angle", s["angle"])
    if alpha <= 0:
        return
    if scale != 1:
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.BICUBIC)
    if angle:
        image = image.rotate(-angle, Image.BICUBIC, expand=True)
    if alpha < 1:
        image = image.copy()
        image.putalpha(image.getchannel("A").point(lambda a: round(a * alpha)))
    canvas.alpha_composite(*placed(image, now.get("x", s["x"]) + s["width"] / 2, now.get("y", s["y"]) + s["height"] / 2))


def keep_inside(layer: Image.Image, mask: Image.Image) -> Image.Image:
    alpha = np.asarray(layer.getchannel("A")).astype(float) * np.asarray(mask.getchannel("A")) / 255
    layer.putalpha(Image.fromarray(alpha.astype("uint8")))
    return layer
