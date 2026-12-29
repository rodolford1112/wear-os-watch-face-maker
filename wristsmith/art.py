"""Opens the artwork, removes its backdrop, adjusts the color and places it on screen."""

from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, UnidentifiedImageError

from .colors import CENTER, SCREEN, brighten
from .i18n import UserError

EMPTY = (0, 0, 0, 0)
FONTS = Path(__file__).parent / "fonts"
# An [art] that changes nothing, for pictures that only use some of its options.
PLAIN = {"file": "", "size": 480, "crop": "none", "remove_background": False, "tolerance": 12,
         "brightness": 1.0, "contrast": 1.0, "saturation": 1.0, "darken_neutrals": 0.0}


@functools.lru_cache(maxsize=16)
def _open(path: str, _stamp: int) -> Image.Image:
    try:
        image = Image.open(path)
        image.thumbnail((1600, 1600), Image.LANCZOS)
        return image.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise UserError("Could not open the image {name}: {detail}", name=Path(path).name, detail=error) from None


def open_image(path: str) -> Image.Image:
    file = Path(path)
    if not file.is_file():
        raise UserError("Image not found: {path}.", path=path)
    return _open(str(file), file.stat().st_mtime_ns)


def resize_rgba(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Resize with premultiplied alpha, so the edges get no halo."""
    return image.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")


def remove_background(image: Image.Image, tolerance: int) -> Image.Image:
    """Erase the corner color, but only where it connects to the image border."""
    width, height = image.size
    rgb = np.asarray(image.convert("RGB")).astype(int)
    corners = np.array([rgb[2, 2], rgb[2, -3], rgb[-3, 2], rgb[-3, -3]])
    background = np.median(corners, axis=0)
    similar = np.abs(rgb - background).max(-1) <= tolerance

    # A one pixel frame joins all sides; the flood fill enters through it.
    flood = Image.new("L", (width + 2, height + 2), 255)
    flood.paste(Image.fromarray((similar * 255).astype("uint8")), (1, 1))
    ImageDraw.floodfill(flood, (0, 0), 128)
    outside = np.asarray(flood)[1:-1, 1:-1] == 128

    alpha = Image.fromarray(((~outside) * 255).astype("uint8")).filter(ImageFilter.MinFilter(3))
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.7))
    previous = np.asarray(image.getchannel("A")).astype(float) / 255
    out = image.copy()
    out.putalpha(Image.fromarray((np.asarray(alpha) * previous).astype("uint8")))
    return out


def adjust_color(image: Image.Image, op: dict) -> Image.Image:
    a = np.asarray(image).astype(float) / 255
    rgb = a[..., :3]
    if op["contrast"] != 1:
        rgb = np.clip((rgb - 0.5) * op["contrast"] + 0.5, 0, 1)
    if op["saturation"] != 1:
        gray = rgb.mean(-1, keepdims=True)
        rgb = np.clip(gray + (rgb - gray) * op["saturation"], 0, 1)
    if op["darken_neutrals"]:
        colorful = np.clip((rgb.max(-1) - rgb.min(-1) - 0.10) / 0.14, 0, 1)[..., None]
        dark = rgb ** (1 + 0.4 * op["darken_neutrals"]) * (1 - 0.7 * op["darken_neutrals"])
        rgb = rgb * colorful + dark * (1 - colorful)
    rgb = brighten(rgb, op["brightness"])
    return Image.fromarray((np.dstack([rgb, a[..., 3]]) * 255).astype("uint8"), "RGBA")


def _trim(image: Image.Image) -> Image.Image:
    box = image.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if not box:
        raise UserError("Nothing is left of the artwork. Lower the tolerance or turn off remove_background.")
    return image.crop(box)


def picture(op: dict) -> Image.Image:
    """The picture with its settings applied, at its final size."""
    image = open_image(op["file"])
    if op["remove_background"]:
        image = remove_background(image, op["tolerance"])
    image = _trim(image)
    if op["crop"] == "circle":
        side = min(image.size)
        image = image.crop((
            (image.width - side) // 2, (image.height - side) // 2,
            (image.width + side) // 2, (image.height + side) // 2))
    scale = op["size"] / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    image = adjust_color(resize_rgba(image, size), op)
    if op["crop"] == "circle":
        disc = Image.new("L", (size[0] * 3, size[1] * 3))
        ImageDraw.Draw(disc).ellipse((0, 0, disc.width - 1, disc.height - 1), fill=255)
        alpha = np.minimum(np.asarray(disc.resize(size, Image.LANCZOS)), np.asarray(image.getchannel("A")))
        image.putalpha(Image.fromarray(alpha))
    return image


def prepare(op: dict) -> Image.Image | None:
    """A 480 x 480 layer holding only the artwork, or None if there is none."""
    if not op["file"]:
        return None
    image = picture(op)
    size = image.size
    layer = Image.new("RGBA", (SCREEN, SCREEN), EMPTY)
    # paste accepts positions off screen; alpha_composite does not
    layer.paste(image, (round(CENTER - size[0] / 2 + op["x"]), round(CENTER - size[1] / 2 + op["y"])))
    return layer


def shadow(layer: Image.Image, strength: float) -> Image.Image:
    alpha = Image.new("L", layer.size)
    alpha.paste(layer.getchannel("A"), (0, 3))
    alpha = alpha.filter(ImageFilter.GaussianBlur(8)).point(lambda v: round(v * strength))
    dark = Image.new("RGBA", layer.size, (0, 0, 0, 255))
    dark.putalpha(alpha)
    return dark
