"""Hand styles.

A hand is a symmetric profile: pairs of (distance from the pivot, half width),
from tail to tip. The left side gets the light color and the right side the dark
one, which gives the faceted look. To add a style, write a function with the
decorator below and add its name to options.HANDS.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .colors import rgb8

K = 6
MARGIN = 14
HOUR, MINUTE, SECOND = 114, 184, 206
STYLES = {}


@dataclass
class Hand:
    image: Image.Image
    pivot: int  # distance from the top of the image to the center of the watch


class Bench:
    """Drawing board with the pivot at the origin and the tip pointing up."""

    def __init__(self, op: dict, length: float, half: float, tail: float = 24):
        self.ex, self.ey = op["width"], op["length"]
        self.light, self.dark = rgb8(op["color"]), rgb8(op["color2"])
        self.lume, self.accent = rgb8(op["lume"]), rgb8(op["accent"])
        width = 2 * (round(half * self.ex) + MARGIN)
        self.pivot = round(length * self.ey) + MARGIN
        height = self.pivot + round(tail * self.ey) + MARGIN
        self.image = Image.new("RGBA", (width * K, height * K))
        self.d = ImageDraw.Draw(self.image)
        self.cx = width * K / 2

    def p(self, x, r):
        return self.cx + x * self.ex * K, (self.pivot - r * self.ey) * K

    def polygon(self, points, color):
        self.d.polygon([self.p(x, r) for x, r in points], fill=color)

    def faceted(self, profile):
        for side, color in ((-1, self.light), (1, self.dark)):
            self.polygon([(0, profile[0][0])] + [(side * m, r) for r, m in profile] + [(0, profile[-1][0])], color)

    def fill(self, profile, color):
        self.polygon([(-m, r) for r, m in profile] + [(m, r) for r, m in reversed(profile)], color)

    def disc(self, r, radius, color, hole=0.0):
        x, y = self.p(0, r)
        for size, ink in ((radius, color), (hole, (0, 0, 0, 0))):
            q = size * self.ex * K
            if q:
                self.d.ellipse((x - q, y - q, x + q, y + q), fill=ink)

    def finish(self, glow=None, shadow=3.0) -> Hand:
        image = self.image.resize((self.image.width // K, self.image.height // K), Image.LANCZOS)
        alpha = image.getchannel("A")
        out = Image.new("RGBA", image.size)
        layers = [((0, 0, 0), 3, shadow)] * 2 + ([(glow, 5, 3.5)] * 2 if glow else [])
        for color, spread, blur in layers:
            blob = Image.new("RGBA", image.size, color + (0,))
            blob.putalpha(alpha.filter(ImageFilter.MaxFilter(spread)).filter(ImageFilter.GaussianBlur(blur)))
            out.alpha_composite(blob)
        out.alpha_composite(image)
        return Hand(out, self.pivot)


def style(func):
    STYLES[func.__name__.lstrip("_")] = func
    return func


@style
def classic(op, length, is_hour):
    """Silver rim, bright filling and a short tip."""
    m = 8.5 if is_hour else 6.5
    o = Bench(op, length, m)
    shoulder = length - m * 1.24
    o.faceted([(-21, m * .8), (shoulder, m), (length, 0)])
    o.fill([(26, m * .9 - 2.6), (shoulder - 1, m - 2.6), (length - 4, 0)], o.lume)
    return o.finish()


@style
def baton(op, length, is_hour):
    """A straight bar with a luminous line in the middle."""
    m = 6 if is_hour else 4.5
    o = Bench(op, length, m)
    o.faceted([(-22, m), (length, m)])
    o.fill([(length * .38, m * .42), (length - 5, m * .42)], o.lume)
    return o.finish()


@style
def blade(op, length, is_hour):
    """A long two-tone lozenge with a colored tip."""
    m = 12 if is_hour else 9
    o = Bench(op, length, m, 28)
    shoulder = length - m * 3.8
    o.faceted([(-26, m * .42), (shoulder, m), (length, 0)])
    o.fill([(length - m * 2.7, 0), (length - m * 2.2, m * .58), (length, 0)], o.accent)
    return o.finish()


@style
def sword(op, length, is_hour):
    """Thin at the center, widening near the tip."""
    m = 11 if is_hour else 8.5
    o = Bench(op, length, m)
    shoulder = length * (.70 if is_hour else .80)
    o.faceted([(-20, 4), (0, 4), (shoulder, m), (length, 0)])
    o.fill([(length * .30, 2.2), (shoulder, m - 3.2), (length - 9, 0)], o.lume)
    return o.finish()


@style
def leaf(op, length, is_hour):
    """A leaf curve, elegant and unfilled."""
    m = 9.5 if is_hour else 7.5
    o = Bench(op, length, m)
    t = np.linspace(0, 1, 40)
    body = [(float(length * v), float(1.6 + (m - 1.6) * np.sin(np.pi * v ** .8) ** 1.3) * (1 if v < .98 else .2)) for v in t]
    o.faceted([(-24, 2.4), (-10, 2.0)] + body)
    return o.finish()


@style
def cathedral(op, length, is_hour):
    """Stained glass windows split by crossbars."""
    m = 11.5 if is_hour else 8
    o = Bench(op, length, m)
    start, shoulder = length * .30, length * .80
    o.faceted([(-20, 3.2), (start, 3.2), (start + 9, m), (shoulder, m), (length, 0)])
    o.fill([(start + 4, 0), (start + 11, m - 2.8), (shoulder - 1, m - 2.8), (length - 9, 0)], o.lume)
    for r in (np.linspace(start + 9, shoulder, 4 if is_hour else 5)[1:]):
        o.fill([(r - 1.2, m - 2), (r + 1.2, m - 2)], o.dark)
    o.fill([(start + 9, .9), (length - 9, .9)], o.dark)
    return o.finish()


@style
def skeleton(op, length, is_hour):
    """Just the frame, so the artwork shows through."""
    m = 9 if is_hour else 7.5
    o = Bench(op, length, m)
    shoulder = length - m * 1.6
    o.faceted([(-20, m * .7), (shoulder, m), (length, 0)])
    o.fill([(18, m * .74 - 2.4), (length * .66, m - 2.8)], (0, 0, 0, 0))
    o.fill([(length * .70, m - 2.8), (shoulder, m - 2.8), (length - 4.5, 0)], o.lume)
    return o.finish()


@style
def breguet(op, length, is_hour):
    """A thin stem with a hollow moon near the tip."""
    radius = 10 if is_hour else 8
    center = length * (.68 if is_hour else .76)
    o = Bench(op, length, radius)
    o.faceted([(-24, 2.8), (center, 2.1), (length, .5)])
    o.disc(center, radius, o.light, radius * .58)
    return o.finish()


@style
def arrow(op, length, is_hour):
    """A stem with a broad arrow at the tip."""
    m = 14 if is_hour else 10
    o = Bench(op, length, m)
    base = length - m * 2.1
    o.faceted([(-22, 3.4), (base, 2.6), (base - m * .35, m), (length, 0)])
    o.fill([(base + 1, 0), (base + 2, m * .48), (length - m * .65, 0)], o.lume)
    return o.finish()


@style
def mercedes(op, length, is_hour):
    """The hour hand carries the three-spoke disc of diving watches."""
    if not is_hour:
        return baton(op, length, is_hour)
    radius, center = 13, length * .66
    o = Bench(op, length, radius)
    o.faceted([(-20, 4.4), (center, 4.4), (length - 16, 4.4), (length, 0)])
    o.disc(center, radius, o.light)
    o.disc(center, radius - 2.8, o.lume)
    x, y = o.p(0, center)
    for angle in (90, 210, 330):
        q = (radius - 1.5) * o.ex * K
        tip = (x + q * np.cos(np.deg2rad(angle)), y + q * np.sin(np.deg2rad(angle)))
        o.d.line([(x, y), tip], fill=o.light, width=round(2.6 * K))
    o.fill([(center + radius + 1, 2), (length - 14, 2), (length - 5, 0)], o.lume)
    return o.finish()


@style
def syringe(op, length, is_hour):
    """A thick luminous body and a needle, as on pilot watches."""
    m = 9 if is_hour else 7
    o = Bench(op, length, m)
    end = length * (.70 if is_hour else .78)
    o.faceted([(-20, 3), (14, 3), (22, m), (end, m), (end + 6, 1.6), (length, .7)])
    o.fill([(25, m - 2.4), (end - 2, m - 2.4)], o.lume)
    return o.finish()


@style
def neon(op, length, is_hour):
    """A lit tube in the accent color."""
    m = 5 if is_hour else 3.8
    o = Bench(op, length, m, 4)
    x0, y0 = o.p(-m, length)
    x1, y1 = o.p(m, 0)
    o.d.rounded_rectangle((x0, y0, x1, y1), (x1 - x0) / 2, fill=o.lume)
    return o.finish(glow=o.accent, shadow=5)


def _second_hand(op, design):
    o = Bench(op, SECOND, 14, 54)
    color = o.accent
    o.fill([(-28 if design == "crosshair" else -40, 1.8), (0, 1.7), (SECOND, .8)], color)
    if design == "crosshair":
        o.disc(-38, 11, color, 8.4)
        x, y = o.p(0, -38)
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            o.d.line((x + dx * 4 * K, y + dy * 4 * K, x + dx * 14 * K, y + dy * 14 * K), fill=color, width=round(2.4 * K))
    elif design == "lollipop":
        o.disc(SECOND * .74, 7.5, color, 0)
        o.disc(SECOND * .74, 4.6, o.lume)
        o.disc(-36, 5, color)
    elif design == "arrow":
        base = SECOND - 26
        o.fill([(base - 4, 8), (base, 8), (SECOND, 0)], color)
    else:
        o.disc(-38, 6, color)
    return o.finish(glow=o.accent if op["style"] == "neon" else None, shadow=2.0)


def cap(op) -> Image.Image:
    """The disc covering the spot where the hands meet. Always 34 x 34."""
    image = Image.new("RGBA", (34 * K, 34 * K))
    d = ImageDraw.Draw(image)
    for radius, color in ((12, (0, 0, 0)), (10, rgb8(op["color"])), (6, rgb8(op["accent"])), (2, (15, 15, 18))):
        d.ellipse([(17 - radius) * K, (17 - radius) * K, (17 + radius) * K, (17 + radius) * K], fill=color)
    return image.resize((34, 34), Image.LANCZOS)


def prepare(op: dict) -> dict[str, Hand]:
    draw = STYLES[op["style"]]
    ready = {"hour": draw(op, HOUR, True), "minute": draw(op, MINUTE, False)}
    if op["seconds"] != "none":
        ready["second"] = _second_hand(op, op["seconds"])
    return ready
