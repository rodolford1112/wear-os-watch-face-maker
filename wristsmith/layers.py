"""Extra pictures: behind the artwork, on it, or floating above it with a movement of their own."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from . import art, motion
from .colors import SCREEN, brighten, hex_rgb
from .options import SECTIONS, Option, _choice, _num, _switch, check_items

MAX_LAYERS = 6
MARGIN = 26  # room for the shadow around a floating picture
PLACES = ("float", "background", "artwork", "top")
MOTIONS = ("still", "tilt", "turn", "spin", "spin_back", "swing", "pulse", "hover")
_SHARED = {o.name: o for o in SECTIONS["art"]}

OPTIONS: tuple[Option, ...] = (
    Option("file", "file", "", "Picture of this layer (PNG, WebP or JPG)."),
    _choice("place", "float", PLACES, "float: above the artwork, free to move. background: painted behind the artwork. artwork: painted on it. top: above the hands."),
    _num("x", 240, 0, SCREEN, "Horizontal center."),
    _num("y", 240, 0, SCREEN, "Vertical center."),
    _num("size", 240, 16, 960, "Longest side of the picture, in pixels."),
    _num("angle", 0, -180, 180, "Turns the picture, in degrees."),
    _choice("motion", "tilt", MOTIONS, "How a floating layer moves. tilt and turn follow your wrist; the others move by themselves."),
    _num("depth", 14, -80, 80, "How far it moves. Negative goes the other way, as if it were further away."),
    _num("speed", 1.0, 0.25, 5.0, "Speed of the movements that do not follow the wrist."),
    _switch("light", True, "The soft light also falls on this layer."),
    _num("opacity", 1.0, 0.05, 1.0, "Opacity of the layer."),
    _num("shadow", 0.6, 0.0, 1.0, "Shadow under the layer."),
    *(_SHARED[name] for name in ("crop", "remove_background", "tolerance", "brightness", "contrast", "saturation")),
)


@dataclass
class Layer:
    cfg: dict
    sprite: dict
    images: dict[str, Image.Image] = field(default_factory=dict)  # name -> picture; "..._lit" has no shadow
    lit: bool = False

    @property
    def shape(self) -> dict:
        """The picture alone, without its shadow."""
        return {**self.sprite, "resource": self.sprite["resource"] + "_lit"}


def defaults() -> dict[str, Any]:
    return {o.name: o.default for o in OPTIONS}


def check(items: Any) -> list[dict[str, Any]]:
    return check_items("layers", OPTIONS, items, MAX_LAYERS, lambda item, where: defaults())


def is_painted(op: dict) -> bool:
    """These become part of the scene; the others are pictures of their own on the watch."""
    return op["place"] in ("background", "artwork")


def picture(op: dict) -> Image.Image | None:
    if not op["file"]:
        return None
    image = art.picture({**art.PLAIN, **{k: op[k] for k in ("file", "size", "crop", "remove_background", "tolerance", "brightness", "contrast", "saturation")}})
    if op["angle"]:
        image = image.rotate(-op["angle"], Image.BICUBIC, expand=True)
    if op["opacity"] < 1:
        image.putalpha(image.getchannel("A").point(lambda a: round(a * op["opacity"])))
    return image


def on_screen(op: dict) -> Image.Image | None:
    image = picture(op)
    if image is None:
        return None
    layer = Image.new("RGBA", (SCREEN, SCREEN))
    layer.paste(image, (round(op["x"] - image.width / 2), round(op["y"] - image.height / 2)))
    return layer


def _movement(op: dict) -> dict[str, str]:
    depth, rate = op["depth"], motion.cycles
    return {
        "still": {},
        "tilt": {"dx": f"{depth} * tx", "dy": f"{depth} * ty"},
        "turn": {"angle": f"{depth * 2} * tx"},
        "spin": {"angle": f'360 * {motion.turn(rate(4, op["speed"]))}'},
        "spin_back": {"angle": f'360 - 360 * {motion.turn(rate(4, op["speed"]))}'},
        "swing": {"angle": f'{depth} * {motion.sway(rate(20, op["speed"]))}'},
        "pulse": {"scale": f'1 + {abs(depth) / 160:.3f} * {motion.sway(rate(24, op["speed"]))}'},
        "hover": {"dy": f'{depth} * {motion.sway(rate(14, op["speed"]))}'},
    }[op["motion"]]


def prepare(op: dict, number: int, light: dict) -> Layer | None:
    image = picture(op)
    if image is None:
        return None
    plain = Image.new("RGBA", (image.width + 2 * MARGIN, image.height + 2 * MARGIN))
    plain.paste(image, (MARGIN, MARGIN))
    name, lit = f"layer_{number}", op["light"] and light["effect"] == "soft" and op["place"] == "float"
    data = np.asarray(plain).astype(float) / 255
    base, bright = plain, plain
    if lit:
        base = Image.fromarray((np.dstack([data[..., :3] * light["shade"], data[..., 3]]) * 255).astype("uint8"), "RGBA")
        rgb = brighten(data[..., :3], light["strength"])
        rgb = np.clip(rgb + hex_rgb(light["color"]) * .10 * data[..., :3].max(-1, keepdims=True), 0, 1)
        bright = Image.fromarray((np.dstack([rgb, data[..., 3]]) * 255).astype("uint8"), "RGBA")
    if op["shadow"]:
        dark = Image.new("L", plain.size)
        dark.paste(plain.getchannel("A"), (0, 5))
        dark = dark.filter(ImageFilter.GaussianBlur(7)).point(lambda a: round(a * op["shadow"]))
        whole = Image.new("RGBA", plain.size, (0, 0, 0, 255))
        whole.putalpha(dark)
        whole.alpha_composite(base)
        base = whole
    return Layer(op, motion.sprite(name, base, op["x"], op["y"], **_movement(op)), {name: base, f"{name}_lit": bright}, lit)
