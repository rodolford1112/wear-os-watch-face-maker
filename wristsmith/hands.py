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


@style
def dauphine(op, length, is_hour):
    """A long faceted triangle, wide at the center."""
    m = 10.5 if is_hour else 8.5
    o = Bench(op, length, m)
    o.faceted([(-20, 1.5), (9, m), (length, 0)])
    return o.finish()


@style
def alpha(op, length, is_hour):
    """A thin neck that opens into a long lozenge."""
    m = 9.5 if is_hour else 7.5
    o = Bench(op, length, m)
    o.faceted([(-22, 2.6), (16, 1.8), (length * .30, m), (length, 0)])
    return o.finish()


@style
def lance(op, length, is_hour):
    """A slim shaft with a spearhead and a collar."""
    m = 9 if is_hour else 7.5
    o = Bench(op, length, m)
    head = length * (.62 if is_hour else .74)
    o.faceted([(-24, 3.4), (-14, 2), (head - 7, 2), (head - 7, 5), (head - 3, 5), (head - 3, 2), (head + 12, m), (length, 0)])
    return o.finish()


@style
def spade(op, length, is_hour):
    """The ace of spades of old pocket watches."""
    m = 13 if is_hour else 10
    o = Bench(op, length, m)
    base = length - m * 2.5
    o.faceted([(-22, 3), (0, 2.4), (base - 3, 1.8), (base - 4, m * .42), (base, m * .5)])
    heart = [(base + m * 2.5 * v, m * float(np.sin(np.pi * v ** .55) ** .8 if 0 < v < 1 else 0)) for v in np.linspace(0, 1, 40)]
    o.faceted(heart)
    return o.finish()


@style
def louis(op, length, is_hour):
    """Openwork scrolls, as in a castle clock."""
    m = 12 if is_hour else 9.5
    o = Bench(op, length, m)
    o.faceted([(-24, 3), (0, 2.2), (length, .6)])
    places = ((.36, .62), (.56, 1), (.74, .6)) if is_hour else ((.34, .5), (.52, .74), (.70, 1), (.84, .5))
    for place, size in places:
        for side in (-1, 1):
            x, y = o.p(side * m * size * .5, length * place)
            r = m * size * .5 * K
            o.d.ellipse((x - r * o.ex, y - r * 1.35, x + r * o.ex, y + r * 1.35), outline=o.light if side < 0 else o.dark, width=round(2.3 * K))
        o.disc(length * place - m * size * .9, 2.8, o.light)
    o.faceted([(length * .88, 0), (length * .91, m * .34), (length, 0)])
    return o.finish()


@style
def plongeur(op, length, is_hour):
    """A big block for reading underwater; the minutes take the accent color."""
    m = 10 if is_hour else 11
    o = Bench(op, length, m)
    neck = length * (.40 if is_hour else .34)
    side = o.light if is_hour else o.accent
    o.faceted([(-20, 4), (neck, 4)])
    o.fill([(neck, 4), (neck + 9, m), (length - 9, m), (length, m * .3)], side)
    o.fill([(neck + 6, 2.5), (neck + 12, m - 3.4), (length - 11, m - 3.4), (length - 5, m * .2)], o.lume)
    return o.finish()


@style
def snowflake(op, length, is_hour):
    """A square lozenge near the tip, from the divers of the seventies."""
    m = 14 if is_hour else 9
    o = Bench(op, length, m)
    if not is_hour:
        o.faceted([(-20, 4.6), (length - 26, 4.6), (length - 26, m), (length - 9, m), (length, 0)])
        o.fill([(24, 2), (length - 23, 2), (length - 23, m - 2.8), (length - 10, m - 2.8), (length - 5, 0)], o.lume)
        return o.finish()
    middle = length - m * 1.9
    o.faceted([(-20, 4.6), (middle - m * .68, 4.6), (middle, m), (middle + m * .68, 4.6), (length - 5, 4.6), (length, 0)])
    o.fill([(24, 2), (middle - m * .66, 2), (middle, m - 3.8), (middle + m * .66, 2), (length - 6, 2), (length - 3, 0)], o.lume)
    return o.finish()


@style
def pencil(op, length, is_hour):
    """Straight sides, a sharp point and a colored lead."""
    m = 7 if is_hour else 5.5
    o = Bench(op, length, m)
    o.faceted([(-20, m), (length - m * 2.6, m), (length, 0)])
    o.fill([(length - m * .95, m * .37), (length, 0)], o.accent)
    o.fill([(20, m * .34), (length - m * 3.2, m * .34)], o.lume)
    return o.finish()


@style
def cutout(op, length, is_hour):
    """Triangles cut out of the metal, like a bridge."""
    m = 10.5 if is_hour else 8.5
    o = Bench(op, length, m)
    o.faceted([(-20, m * .6), (10, m), (length * .86, m * .62), (length, 0)])
    count = 4 if is_hour else 7
    edges = np.linspace(18, length * .84, count + 1)
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        side = 1 if i % 2 else -1
        wide = (m * (1 - .38 * a / (length * .86)) - 2.4) * side
        o.polygon([(-wide, a + 2), (wide, a + 2), (-wide * .9, b - 1)], (0, 0, 0, 0))
    return o.finish()


@style
def obelisk(op, length, is_hour):
    """A tapering pillar with a pyramid on top."""
    m = 9.5 if is_hour else 7.5
    o = Bench(op, length, m)
    top = length - m * 1.7
    o.faceted([(-18, m * .8), (0, m), (top, m * .62)])
    o.faceted([(top + 1.5, 0), (top + 1.5, m * .62), (length, 0)])
    o.fill([(22, .9), (top - 5, .9)], o.accent)
    return o.finish()


@style
def ladder(op, length, is_hour):
    """Two rails joined by rungs."""
    m = 9 if is_hour else 7.5
    o = Bench(op, length, m)
    o.faceted([(-20, m), (length - m, m), (length, 0)])
    count = 5 if is_hour else 9
    edges = np.linspace(16, length - m - 1, count + 1)
    for a, b in zip(edges, edges[1:]):
        o.fill([(a + 1.3, m - 2.7), (b - 1.3, m - 2.7)], (0, 0, 0, 0))
    return o.finish()


@style
def hourglass(op, length, is_hour):
    """Narrow in the middle, as the name says."""
    m = 10 if is_hour else 8
    o = Bench(op, length, m)
    waist, end = length * .50, length * .90
    curve = [(12 + (end - 12) * v, m * (.24 + .76 * abs(2 * v - 1) ** 1.5)) for v in np.linspace(0, 1, 36)]
    o.faceted([(-20, m * .5), *[(float(r), float(w)) for r, w in curve], (length, 0)])
    o.fill([(waist + (end - waist) * .30, 0), (end - 2, m * .66), (length - 7, 0)], o.lume)
    return o.finish()


@style
def lightning(op, length, is_hour):
    """A bolt that zigzags to the edge."""
    m = 11 if is_hour else 9
    o = Bench(op, length, m)
    o.faceted([(-20, 3), (10, 3)])
    a, b = length * .44, length * .66
    left = [(-3.4, 0), (-m, a), (-1, a - 5), (-m * .72, b), (-.6, b - 6), (0, length)]
    right = [(m * .72, b - 13), (1.4, b - 8), (m, a - 15), (3.4, a - 9), (3.4, 0)]
    o.polygon(left + right, o.dark)
    o.polygon(left + [(-1.2, b - 9), (0, a), (0, 0)], o.light)
    return o.finish()


@style
def crescent(op, length, is_hour):
    """A stem that ends in a crescent moon with a star."""
    radius = 13 if is_hour else 10.5
    center = length - radius * 1.2
    o = Bench(op, length, radius)
    o.faceted([(-24, 3), (0, 2.4), (center - radius + 1, 1.7)])
    o.disc(center, radius, o.light)
    o.disc(center + radius * .42, radius * .78, (0, 0, 0, 0))
    points = [(radius * .36 * (1 if i % 2 == 0 else .42) * float(np.sin(np.pi * i / 5)),
               center + radius * .55 + radius * .36 * (1 if i % 2 == 0 else .42) * float(np.cos(np.pi * i / 5))) for i in range(10)]
    o.polygon(points, o.accent)
    return o.finish()


@style
def pixel(op, length, is_hour):
    """Steps of square pixels."""
    step = 4.2 if is_hour else 3.6
    o = Bench(op, length, step * 2.5)
    rows = int(length // step)
    for i in range(-4, rows):
        wide = 2.5 if i < rows * .72 else 1.5 if i < rows * .90 else .5
        o.fill([(i * step, wide * step), ((i + 1) * step + .1, wide * step)], o.dark)
        o.fill([(i * step, max(wide - 1, .5) * step), ((i + 1) * step + .1, max(wide - 1, .5) * step)], o.light if i % 6 else o.accent)
    return o.finish()


@style
def wave(op, length, is_hour):
    """A ribbon that sways to the tip."""
    m = 9.5 if is_hour else 8
    o = Bench(op, length, m)
    t = np.linspace(0, 1, 90)
    sway = np.sin(t * np.pi * (3 if is_hour else 5)) * m * .55 * np.sin(np.pi * np.clip(t * 1.02, 0, 1)) ** .5
    half = (m * .44) * (1 - t ** 6) + .3
    r = -20 + (length + 20) * t
    middle = list(zip(sway, r))
    o.polygon([*zip(sway - half, r), *reversed(middle)], o.light)
    o.polygon([*middle, *reversed(list(zip(sway + half, r)))], o.dark)
    return o.finish()


@style
def circuit(op, length, is_hour):
    """Tracks and nodes of a circuit board."""
    m = 10 if is_hour else 8.5
    o = Bench(op, length, m)
    o.fill([(-20, 2.2), (length - 7, 2.2)], o.light)
    for i, place in enumerate(np.linspace(.26, .78, 3 if is_hour else 5)):
        side, r = 1 if i % 2 else -1, length * float(place)
        o.polygon([(0, r - 1.6), (side * (m - 3), r + m - 5), (side * (m - 3), r + m - 1), (0, r + 2.6)], o.light)
        x, y = o.p(side * (m - 3), r + m)
        for radius, color in ((3.6, o.light), (1.9, o.lume)):
            o.d.ellipse([x - radius * K, y - radius * K, x + radius * K, y + radius * K], fill=color)
    o.disc(length - 6, 6, o.accent, 2.6)
    return o.finish()


@style
def feather(op, length, is_hour):
    """A quill, with its barbs."""
    m = 11 if is_hour else 9
    o = Bench(op, length, m)
    start = length * .28
    t = np.linspace(0, 1, 50)
    body = [(float(start + (length - start) * v), float(m * np.sin(np.pi * v ** .72) ** .75) if 0 < v < 1 else 0.0) for v in t]
    o.faceted(body)
    for i, place in enumerate(np.linspace(.12, .86, 7 if is_hour else 11)):
        r, side = start + (length - start) * float(place), 1 if i % 2 else -1
        o.polygon([(side * .8, r), (side * (m + 1), r + m * .75), (side * (m + 1), r + m * .75 + 2.2)], (0, 0, 0, 0))
    o.fill([(-24, 2.2), (start, 1.6), (length - 3, .6)], o.lume)
    return o.finish()


@style
def beads(op, length, is_hour):
    """A string of pearls that shrink towards the tip."""
    m = 7.5 if is_hour else 6
    o = Bench(op, length, m)
    o.fill([(-20, 1.4), (length - 3, .9)], o.dark)
    r, i = 20.0, 0
    while r < length - 3:
        radius = m * (1 - .55 * r / length)
        o.disc(r, radius, o.dark)
        x, y = o.p(-radius * .18, r + radius * .18)
        q = radius * .74 * K
        o.d.ellipse([x - q, y - q, x + q, y + q], fill=o.accent if i % 4 == 3 else o.light)
        r, i = r + radius * 2.05, i + 1
    return o.finish()


@style
def trident(op, length, is_hour):
    """Three prongs at the tip."""
    m = 12 if is_hour else 9.5
    o = Bench(op, length, m)
    fork = length - m * 2.6
    o.faceted([(-22, 3.4), (fork, 2.4)])
    o.faceted([(fork, 0), (fork, m), (fork + 4, m)])
    for x, tip in ((0, length), (-(m - 1.6), length - m * .7), (m - 1.6, length - m * .7)):
        o.polygon([(x - 1.6, fork), (x - 1.6, tip - 10), (x - 3.4, tip - 10), (x, tip), (x, fork)], o.light)
        o.polygon([(x + 1.6, fork), (x + 1.6, tip - 10), (x + 3.4, tip - 10), (x, tip), (x, fork)], o.dark)
    return o.finish()


def _second_hand(op, design):
    o = Bench(op, SECOND, 14, 54)
    color = o.accent
    if design == "needle":
        o.fill([(-14, 1.5), (0, 1.5), (SECOND, .5)], color)
        return o.finish(glow=o.accent if op["style"] == "neon" else None, shadow=2.0)
    if design == "moon":  # cut before drawing the stem
        o.disc(-37, 10, color)
        o.disc(-32, 8, (0, 0, 0, 0))
    o.fill([(-28 if design in ("crosshair", "moon", "star") else -40, 1.8), (0, 1.7), (SECOND, .8)], color)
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
    elif design == "paddle":
        o.fill([(-52, 4.5), (-22, 4.5)], color)
        o.fill([(SECOND * .60, 4.5), (SECOND * .78, 4.5)], color)
        o.fill([(SECOND * .60 + 2.5, 2.4), (SECOND * .78 - 2.5, 2.4)], o.lume)
    elif design == "ring":
        o.disc(SECOND * .72, 9, color)
        o.disc(SECOND * .72, 6.4, (0, 0, 0, 0))
        o.disc(-40, 7, color)
        o.disc(-40, 4.4, (0, 0, 0, 0))
    elif design == "star":
        o.polygon([(11 * (1 if i % 2 == 0 else .42) * float(np.sin(np.pi * i / 5)),
                    -38 + 11 * (1 if i % 2 == 0 else .42) * float(np.cos(np.pi * i / 5))) for i in range(10)], color)
    elif design == "moon":
        pass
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
