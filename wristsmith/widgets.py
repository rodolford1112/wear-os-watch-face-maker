"""Widgets: heart rate, steps, calendar dials, moon and everything else that can go anywhere on the dial.

Each widget becomes a short list of parts (image, arc, box, text). The watch XML,
the pictures and the editor all draw from that same list. To add a widget, declare
it in KINDS; if it needs new data, add it to TOKENS or SOURCES as well.
"""

from __future__ import annotations

import functools
import json
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .colors import hex_rgb, mix, rgb8
from .i18n import UserError
from .lettering import FONTS as FONT_FOLDER
from .options import Option, check_value, similar

Q = 4  # everything is painted four times larger and then reduced
MOON_FRAMES = 15  # one for every two days of the lunar month
MAX_WIDGETS = 24
MAX_SLOTS = 8  # limit of the Watch Face Format
GAUGE = (-135, 270)  # first angle and sweep, clockwise from the top
FULL_CIRCLE = (0, 360)

# Live text: what the watch is asked for, and what the pictures show.
TOKENS = {
    "weekday": ("[DAY_OF_WEEK_S]", "WED"), "weekday_long": ("[DAY_OF_WEEK_F]", "Wednesday"),
    "day": ("[DAY]", "8"), "month": ("[MONTH_S]", "OCT"), "year": ("[YEAR]", "2025"),
    "week": ("[WEEK_IN_YEAR]", "41"), "day_of_year": ("[DAY_OF_YEAR]", "281"),
    "heart_rate": ("round([HEART_RATE])", "72"), "steps": ("[STEP_COUNT]", "6241"), "step_goal": ("[STEP_GOAL]", "8000"),
    "battery": ("[BATTERY_PERCENT]", "87"), "battery_temperature": ("round([BATTERY_TEMPERATURE_CELSIUS])", "31"),
    "notifications": ("[UNREAD_NOTIFICATION_COUNT]", "3"), "moon": ("[MOON_PHASE_TYPE_STRING]", "Full Moon"),
    "seconds": ("[SECOND_Z]", "32"), "am_pm": ("[AMPM_STRING]", "AM"), "time_zone": ("[TIMEZONE_ABB]", "GMT"),
    "temperature": ("[WEATHER.TEMPERATURE]", "24"), "weather": ("[WEATHER.CONDITION_NAME]", "Sunny"),
    "high": ("[WEATHER.DAY_TEMPERATURE_HIGH]", "28"), "low": ("[WEATHER.DAY_TEMPERATURE_LOW]", "19"),
    "rain": ("[WEATHER.CHANCE_OF_PRECIPITATION]", "20"), "uv": ("[WEATHER.UV_INDEX]", "6"),
}

# Live amounts from 0 to 1, for needles, rings and bars.
SOURCES = {
    "heart_rate": ("clamp((round([HEART_RATE]) - 40) / 160, 0, 1)", 32 / 160),
    "steps": ("clamp([STEP_PERCENT] / 100, 0, 1)", .78),
    "battery": ("[BATTERY_PERCENT] / 100", .87),
    "battery_temperature": ("clamp([BATTERY_TEMPERATURE_CELSIUS] / 60, 0, 1)", 31 / 60),
    "weekday": ("([DAY_OF_WEEK] - 1) / 7", 3 / 7), "day": ("([DAY] - 1) / 31", 7 / 31),
    "month": ("([MONTH] - 1) / 12", 9 / 12), "week": ("([WEEK_IN_YEAR] - 1) / 53", 40 / 53),
    "day_of_year": ("([DAY_OF_YEAR] - 1) / 366", 280 / 366), "seconds": ("[SECOND] / 60", 32 / 60),
    "hour_24": ("([HOUR_0_23] * 60 + [MINUTE]) / 1440", 608 / 1440),
    "moon": ("[MOON_PHASE_POSITION] / 28", .5),
    "rain": ("[WEATHER.CHANCE_OF_PRECIPITATION] / 100", .2), "uv": ("clamp([WEATHER.UV_INDEX] / 12, 0, 1)", .5),
}


@dataclass(frozen=True)
class Kind:
    styles: tuple[str, ...]
    text: str = ""
    tokens: tuple[str, ...] = ()
    chars: int = 3  # room to leave for the text
    source: str = ""
    icon: str = ""
    marks: tuple[str, ...] = ()  # written around the dial, evenly
    ticks: int = 0
    version: int = 1  # of the Watch Face Format
    provider: str = ""  # an app fills the widget

    @property
    def sweep(self) -> tuple[int, int]:
        return FULL_CIRCLE if self.source in CYCLES else GAUGE


CYCLES = ("weekday", "day", "month", "week", "day_of_year", "seconds", "hour_24")
METER = ("ring", "dial", "bar", "pill", "text")
CALENDAR = ("dial", "window", "pill", "text")
WORDS = ("pill", "text", "window")
WEEKDAYS = ("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
PERCENT = ("0", "25", "50", "75", "100")


def _slot(provider: str) -> Kind:
    return Kind(("slot",), provider=provider)


KINDS: dict[str, Kind] = {
    "heart_rate": Kind(METER, "%s", ("heart_rate",), 3, "heart_rate", "heart", ("40", "80", "120", "160", "200"), 16),
    "steps": Kind(METER, "%s", ("steps",), 5, "steps", "steps", PERCENT, 20),
    "step_goal": Kind(("pill", "text"), "%s", ("step_goal",), 5, icon="flag"),
    "battery": Kind(METER, "%s%%", ("battery",), 4, "battery", "battery", PERCENT, 20),
    "battery_temperature": Kind(METER, "%s°", ("battery_temperature",), 3, "battery_temperature", "thermometer", ("0", "20", "40", "60"), 12),
    "notifications": Kind(("pill", "text"), "%s", ("notifications",), 2, icon="bell"),
    "date": Kind(WORDS, "%s %s", ("weekday", "day"), 7),
    "full_date": Kind(WORDS, "%s %s %s", ("weekday", "day", "month"), 11),
    "weekday": Kind(CALENDAR, "%s", ("weekday",), 4, "weekday", marks=WEEKDAYS, ticks=7),
    "day": Kind(CALENDAR, "%s", ("day",), 2, "day", marks=tuple(str(i) for i in range(1, 32)), ticks=31),
    "month": Kind(CALENDAR, "%s", ("month",), 4, "month", marks=MONTHS, ticks=12),
    "year": Kind(WORDS, "%s", ("year",), 4),
    "week": Kind(CALENDAR, "%s", ("week",), 2, "week", marks=tuple(str(i) for i in range(1, 54)), ticks=53),
    "day_of_year": Kind(("ring", *CALENDAR), "%s", ("day_of_year",), 3, "day_of_year", marks=MONTHS, ticks=12),
    "moon": Kind(("moon", "text"), "%s", ("moon",), 15, "moon"),
    "seconds": Kind(("dial", "ring", "pill", "text"), "%s", ("seconds",), 2, "seconds", marks=("60", "15", "30", "45"), ticks=60),
    "hour_24": Kind(("dial",), source="hour_24", marks=("24", "3", "6", "9", "12", "15", "18", "21"), ticks=24),
    "am_pm": Kind(WORDS, "%s", ("am_pm",), 3),
    "time_zone": Kind(WORDS, "%s", ("time_zone",), 5),
    "temperature": Kind(("pill", "text"), "%s°", ("temperature",), 3, icon="thermometer", version=2),
    "weather": Kind(("pill", "text"), "%s", ("weather",), 13, icon="sun", version=2),
    "high_low": Kind(("pill", "text"), "%s° / %s°", ("high", "low"), 9, icon="thermometer", version=2),
    "rain": Kind(METER, "%s%%", ("rain",), 4, "rain", "drop", PERCENT, 20, 2),
    "uv": Kind(METER, "%s", ("uv",), 2, "uv", "sun", ("0", "3", "6", "9", "12"), 12, 2),
    "next_event": _slot("NEXT_EVENT"),
    "sunrise_sunset": _slot("SUNRISE_SUNSET"),
    "world_clock": _slot("WORLD_CLOCK"),
    "app_shortcut": _slot("APP_SHORTCUT"),
    "favorite_contact": _slot("FAVORITE_CONTACT"),
    "any_app": _slot("EMPTY"),
}
SLOT_SAMPLE = {"next_event": "14:30", "sunrise_sunset": "18:07", "world_clock": "22:08", "app_shortcut": "App",
               "favorite_contact": "Ana", "any_app": "+"}
STYLES = ("ring", "dial", "bar", "pill", "text", "window", "moon", "slot")
STYLE_DEFAULTS: dict[str, dict[str, Any]] = {
    "ring": {"size": 92}, "dial": {"size": 124}, "bar": {"size": 130}, "pill": {"size": 20}, "text": {"size": 22},
    "window": {"size": 26, "background": "#f3efe4", "text_color": "#17181c", "opacity": 1.0},
    "moon": {"size": 92, "opacity": 1.0}, "slot": {"size": 84},
}

# How the editor sorts them.
GROUPS = {
    "Body and watch": ("heart_rate", "steps", "step_goal", "battery", "battery_temperature", "notifications"),
    "Calendar and time": ("date", "full_date", "weekday", "day", "month", "year", "week", "day_of_year", "moon", "seconds", "hour_24", "am_pm", "time_zone"),
    "Weather (Wear OS 5 or newer)": ("temperature", "weather", "high_low", "rain", "uv"),
    "Filled by apps on the watch": ("next_event", "sunrise_sunset", "world_clock", "app_shortcut", "favorite_contact", "any_app"),
}

# Watch faces that already come arranged, offered by the editor.
SETS = {
    "analog_calendar": [
        {"kind": "moon", "x": 240, "y": 128, "size": 104}, {"kind": "weekday", "style": "dial", "x": 126, "y": 240},
        {"kind": "month", "style": "dial", "x": 354, "y": 240}, {"kind": "day", "style": "dial", "x": 240, "y": 350, "size": 136}],
    "health": [
        {"kind": "heart_rate", "x": 128, "y": 240, "color": "#ff5a5f"}, {"kind": "steps", "x": 352, "y": 240, "color": "#5fd38a"},
        {"kind": "battery", "x": 240, "y": 352, "color": "#5fb8ff"}],
    "weather": [
        {"kind": "weather", "x": 240, "y": 120}, {"kind": "high_low", "x": 240, "y": 158},
        {"kind": "rain", "x": 128, "y": 240, "color": "#5fb8ff"}, {"kind": "uv", "x": 352, "y": 240, "color": "#ffc34d"}],
}

OPTIONS = (
    Option("kind", "choice", "", "What the widget shows.", choices=tuple(KINDS)),
    Option("style", "choice", "", "How it is drawn. Each kind has its own styles.", choices=STYLES),
    Option("x", "integer", 240, "Horizontal center.", 0, 480),
    Option("y", "integer", 240, "Vertical center.", 0, 480),
    Option("size", "integer", 0, "Diameter, length of the bar or height of the text, depending on the style.", 12, 480),
    Option("color", "color", "#ffb640", "Color of the needle, the ring and the icon."),
    Option("text_color", "color", "#f4efe2", "Color of the text and the marks."),
    Option("background", "color", "#14161c", "Color behind the widget."),
    Option("opacity", "number", 0.85, "Opacity of the background. 0 removes it.", 0.0, 1.0),
    Option("icon", "switch", True, "Shows the small drawing."),
    Option("label", "text", "", "Short text of your own, such as BPM."),
    Option("names", "text", "", "Your own marks for the dial, separated by commas. Example: DOM, SEG, TER…"),
)
_BY_NAME = {o.name: o for o in OPTIONS}


@dataclass
class Widget:
    cfg: dict
    size: tuple[int, int]
    parts: list[dict]
    images: dict[str, Image.Image] = field(default_factory=dict)

    @property
    def kind(self) -> Kind:
        return KINDS[self.cfg["kind"]]


def defaults(kind: str, style: str | None = None) -> dict[str, Any]:
    style = style or KINDS[kind].styles[0]
    return {**{o.name: o.default for o in OPTIONS}, **STYLE_DEFAULTS[style], "kind": kind, "style": style}


def check(items: Any) -> list[dict[str, Any]]:
    """Validate the [[widgets]] of a file and fill in what is missing."""
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise UserError("Write each widget under its own [[widgets]] line.")
    checked = []
    for number, item in enumerate(items, 1):
        where = f"widgets {number}"
        for name, value in item.items():
            if name not in _BY_NAME:
                raise UserError("[{section}] has no option {name}.", similar(name, _BY_NAME), section=where, name=repr(name))
        if "kind" not in item:
            raise UserError("[{section}] needs a kind. Choose one of {choices}.", section=where, choices=", ".join(KINDS))
        kind = check_value(where, _BY_NAME["kind"], item["kind"])
        style = item.get("style") or KINDS[kind].styles[0]
        if style not in KINDS[kind].styles:
            raise UserError("[{section}] {kind} can be drawn as {choices}.", section=where, kind=kind, choices=", ".join(KINDS[kind].styles))
        whole = defaults(kind, style)
        for name, value in item.items():
            if name != "style":
                whole[name] = check_value(where, _BY_NAME[name], value)
        marks = KINDS[kind].marks
        if style == "dial" and whole["names"] and len(_names(whole["names"])) != len(marks):
            raise UserError("[{section}] names: write {count} words separated by commas.", section=where, count=len(marks))
        checked.append(whole)
    if len(checked) > MAX_WIDGETS:
        raise UserError("Too many widgets: the limit is {limit}.", limit=MAX_WIDGETS)
    if sum(i["style"] == "slot" for i in checked) > MAX_SLOTS:
        raise UserError("The watch accepts up to {limit} widgets filled by apps.", limit=MAX_SLOTS)
    return checked


def _names(text: str) -> list[str]:
    return [n.strip() for n in text.split(",")]


# ---- drawing ----

def _remember(paint):
    """Keep the last pictures, so moving a widget does not paint it again."""
    @functools.lru_cache(maxsize=48)
    def kept(settings: str):
        return paint(json.loads(settings))

    @functools.wraps(paint)
    def ask(w: dict):
        return kept(json.dumps({k: v for k, v in w.items() if k not in ("x", "y")}))
    return ask


def _font(text: str, pixels: float) -> ImageFont.FreeTypeFont:
    latin = all(ord(c) < 0x250 for c in text)
    return ImageFont.truetype(str(FONT_FOLDER / ("rajdhani.ttf" if latin else "russo.ttf")), max(6, round(pixels)))


def _reduce(image: Image.Image) -> Image.Image:
    return image.convert("RGBa").resize((image.width // Q, image.height // Q), Image.LANCZOS).convert("RGBA")


def _plate(size: int, w: dict) -> Image.Image:
    """The sunken disc of a small dial, with a polished rim."""
    y, x = np.mgrid[0:size * Q, 0:size * Q] / Q - size / 2 + .5 / Q
    d, radius = np.hypot(x, y), size / 2 - 1
    light = np.clip(-(x + y) / (1.42 * radius), -1, 1)[..., None]

    def within(limit):
        return np.clip((limit - d) * Q * .7 + .5, 0, 1)

    base = hex_rgb(w["background"])
    rings = .03 * np.sin(d * 3.2)[..., None]
    inside = np.clip(base * (1 - .22 * light) + rings * (.4 + base), 0, 1)
    rim = np.clip(mix(hex_rgb(w["text_color"]), hex_rgb(w["color"]), .45) * (.62 + .38 * light), 0, 1)
    thick = max(1.2, size * .014)
    core = within(radius - thick)
    rgb = mix(rim, inside, core[..., None])
    alpha = within(radius) * (1 - core) + core * w["opacity"]
    if not w["opacity"]:
        alpha = alpha * 0
    return Image.fromarray((np.dstack([rgb, alpha]) * 255).astype("uint8"), "RGBA")


@_remember
def _dial_face(w: dict) -> Image.Image:
    kind, size = KINDS[w["kind"]], w["size"]
    image = _plate(size, w)
    d = ImageDraw.Draw(image)
    start, sweep = kind.sweep
    middle, color = size * Q / 2, rgb8(w["text_color"])

    def point(angle, radius):
        a = math.radians(angle)
        return middle + radius * Q * math.sin(a), middle - radius * Q * math.cos(a)

    own = _names(w["names"]) if w["names"] else None
    marks = own or list(kind.marks)
    gaps = len(marks) if sweep == 360 else len(marks) - 1
    small = size < 150
    if not own:
        if len(marks) in (7, 12) and small:
            marks = [m[0] for m in marks]
        elif len(marks) > 24 and size < 330:  # days and weeks: only one in every few fits
            every = 10 if len(marks) > 31 else 5
            marks = [m if m == "1" or int(m) % every == 0 and int(m) + 2 < len(marks) + 1 else "" for m in marks]
    letters = max((len(m) for m in marks), default=1)
    height = min(size * (.15 if letters < 3 else .115), 2 * math.pi * size * .37 / max(1, sum(map(bool, marks))) / (letters * .48 + .3), 26)
    outer = size / 2 * .93
    lines = kind.ticks + (sweep != 360)
    for i in range(lines):
        angle = start + sweep * i / kind.ticks
        strong = kind.ticks <= 12 or i % (5 if kind.ticks != 20 else 5) == 0
        d.line([point(angle, outer), point(angle, outer - size * (.045 if strong else .028))], fill=color + (255 if strong else 150,),
               width=max(2, round(size * Q * (.012 if strong else .007))))
    for i, mark in enumerate(marks):
        if mark:
            d.text(point(start + sweep * i / gaps, outer - size * .055 - height * .52), mark, font=_font(mark, height * Q), fill=color + (255,), anchor="mm")
    if w["label"]:
        place = (middle, middle + size * Q * (.30 if sweep != 360 else .17))
        d.text(place, w["label"], font=_font(w["label"], size * Q * .115), fill=color + (210,), anchor="mm")
    elif w["icon"] and kind.icon:
        icon = _icon(kind.icon, max(10, round(size * .17)), w["color"])
        icon = icon.resize((icon.width * Q, icon.height * Q), Image.LANCZOS)
        image.alpha_composite(icon, (round(middle - icon.width / 2), round(middle + size * Q * .27 - icon.height / 2)))
    return _reduce(image)


@_remember
def _needle(w: dict) -> Image.Image:
    """Drawn pointing up in a strip as tall as the dial, so it turns around its middle."""
    size = w["size"]
    width = max(10, round(size * .13)) // 2 * 2
    image = Image.new("RGBA", (width * Q, size * Q))
    d = ImageDraw.Draw(image)
    x, y, half = width * Q / 2, size * Q / 2, min(4.5, max(1.3, size * .021)) * Q
    tip, tail = y - size * Q * .335, y + size * Q * .10
    light, dark = rgb8(w["color"]), tuple(round(c * .68) for c in rgb8(w["color"]))
    d.polygon([(x, tip), (x - half, y), (x - half * .7, tail), (x, tail)], fill=light + (255,))
    d.polygon([(x, tip), (x + half, y), (x + half * .7, tail), (x, tail)], fill=dark + (255,))
    for radius, tone in ((min(11, size * .042), light), (min(5, size * .018), rgb8(w["background"]))):
        d.ellipse((x - radius * Q, y - radius * Q, x + radius * Q, y + radius * Q), fill=tone + (255,))
    return _reduce(image)


def _window(width: int, height: int, w: dict) -> Image.Image:
    """The opening on the dial through which a date wheel shows."""
    image = Image.new("RGBA", (width * Q, height * Q))
    d = ImageDraw.Draw(image)
    base, rim = rgb8(w["background"]), rgb8(w["color"])
    box, radius = (0, 0, width * Q - 1, height * Q - 1), height * Q * .14
    d.rounded_rectangle(box, radius, fill=tuple(round(c * .8) for c in rim) + (255,))
    d.rounded_rectangle((Q * .8, Q * .8, box[2] - Q * .8, box[3] - Q * .8), radius * .9, fill=rim + (255,))
    inner = Image.new("L", image.size)
    ImageDraw.Draw(inner).rounded_rectangle((Q * 2, Q * 2, box[2] - Q * 2, box[3] - Q * 2), radius * .7, fill=255)
    fall = np.linspace(0, 1, height * Q)[:, None]
    shade = np.clip(.70 + fall * 2.2, 0, 1) * np.clip(1.06 - fall * .1, 0, 1)  # the edge casts a shadow inside
    card = np.repeat((shade[..., None] * np.array(base)).astype("uint8"), width * Q, axis=1)
    card = Image.fromarray(card, "RGB").convert("RGBA")
    card.putalpha(round(w["opacity"] * 255))
    image.paste(card, (0, 0), inner)
    return _reduce(image)


@functools.lru_cache(maxsize=8)
def _moon_surface(pixels: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Shape and craters, the same for every phase."""
    y, x = (np.mgrid[0:pixels, 0:pixels] + .5) / pixels * 2 - 1
    d = np.hypot(x, y)
    z = np.sqrt(np.clip(1 - d ** 2, 0, 1))
    random = np.random.default_rng(1969)
    ground = np.ones_like(x) * .93
    for cx, cy, r, depth in ((-.32, -.38, .30, .20), (.18, -.30, .22, .22), (.36, .02, .20, .20), (-.52, .10, .30, .18), (-.15, .42, .20, .12), (.60, -.32, .10, .22)):
        ground -= depth * np.clip((r - np.hypot(x - cx, (y - cy) * 1.1) + .05) / .14, 0, 1)
    for _ in range(46):
        cx, cy, r = random.uniform(-.85, .85), random.uniform(-.85, .85), random.uniform(.02, .07)
        e = np.hypot(x - cx, y - cy) / r
        ground += .11 * np.exp(-((e - 1) / .25) ** 2) - .07 * (e < .9)
    return x, d, z, ground


def _moon(w: dict, frame: int) -> Image.Image:
    return _paint_moon(w["size"], w["color"], w["opacity"], frame)


@functools.lru_cache(maxsize=4 * MOON_FRAMES)
def _paint_moon(size: int, color: str, opacity: float, frame: int) -> Image.Image:
    side = size * 2  # twice as large is enough here: there are no thin lines
    y, x = (np.mgrid[0:side, 0:side] + .5) / side * 2 - 1
    sky_d = np.hypot(x, y)
    sky = np.array([.045, .065, .15]) * (1.5 - .6 * sky_d[..., None])
    random = np.random.default_rng(12)
    for _ in range(34):
        a, r, s = random.uniform(0, 6.283), random.uniform(.74, .93), random.uniform(.35, 1)
        sky += (s * np.exp(-(np.hypot(x - r * np.cos(a), y - r * np.sin(a)) / .014) ** 2))[..., None]
    inner = round(side * .70)
    mx, md, mz, ground = _moon_surface(inner)
    phase = 2 * math.pi * frame / (MOON_FRAMES - 1)  # 0 is new, half way is full
    lit = np.clip((mx * math.sin(phase) - mz * math.cos(phase)) * 5 + .5, 0, 1)
    glow = (.045 + .955 * lit) * ground * (.74 + .26 * mz)
    ball = np.clip(glow[..., None] * np.array([1.0, .965, .87]), 0, 1)
    cover = np.clip((1 - md) * inner / 2, 0, 1)[..., None]
    at = (side - inner) // 2
    area = (slice(at, at + inner), slice(at, at + inner))
    sky[area] = mix(sky[area], ball, cover)
    rim = np.clip((sky_d - (1 - 5 / size)) * size / 2, 0, 1)[..., None]
    light = np.clip(-(x + y) / 1.42, -1, 1)[..., None]
    rgb = mix(sky, hex_rgb(color) * (.7 + .3 * light), rim)
    alpha = np.clip((1 - sky_d) * side / 2, 0, 1) * opacity
    image = Image.fromarray((np.clip(np.dstack([rgb, alpha]), 0, 1) * 255).astype("uint8"), "RGBA")
    return image.resize((size, size), Image.LANCZOS)


@functools.lru_cache(maxsize=64)
def _icon(name: str, size: int, color: str) -> Image.Image:
    s = size * 8
    image = Image.new("L", (s, s))
    d = ImageDraw.Draw(image)

    def at(*values):
        return tuple(v * s for v in values)

    if name == "heart":
        t = np.linspace(0, 2 * math.pi, 120)
        hx, hy = 16 * np.sin(t) ** 3, 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
        d.polygon([(s * (.5 + a * .029), s * (.47 - b * .029)) for a, b in zip(hx, hy)], fill=255)
    elif name == "steps":
        for x, y in ((.30, .10), (.70, .30)):
            d.ellipse(at(x - .15, y, x + .15, y + .36), fill=255)
            d.ellipse(at(x - .11, y + .42, x + .11, y + .60), fill=255)
    elif name == "battery":
        d.rounded_rectangle(at(.26, .14, .74, .94), s * .09, fill=255)
        d.rectangle(at(.40, .04, .60, .16), fill=255)
        d.polygon([at(*p) for p in ((.55, .27), (.36, .57), (.49, .57), (.45, .82), (.65, .50), (.52, .50))], fill=0)
    elif name == "bell":
        d.pieslice(at(.20, .12, .80, .84), 180, 360, fill=255)
        d.polygon([at(*p) for p in ((.20, .47), (.80, .47), (.90, .76), (.10, .76))], fill=255)
        d.ellipse(at(.39, .74, .61, .94), fill=255)
    elif name == "flag":
        d.rounded_rectangle(at(.20, .06, .30, .95), s * .04, fill=255)
        d.polygon([at(*p) for p in ((.30, .10), (.88, .32), (.30, .56))], fill=255)
    elif name == "thermometer":
        d.rounded_rectangle(at(.38, .05, .62, .75), s * .12, fill=255)
        d.ellipse(at(.29, .56, .71, .97), fill=255)
        d.rounded_rectangle(at(.46, .14, .54, .44), s * .03, fill=0)
    elif name == "drop":
        d.ellipse(at(.22, .38, .78, .94), fill=255)
        d.polygon([at(*p) for p in ((.50, .05), (.265, .52), (.735, .52))], fill=255)
    else:  # sun
        d.ellipse(at(.29, .29, .71, .71), fill=255)
        for i in range(8):
            a = math.pi * i / 4
            d.line([(s * (.5 + r * math.cos(a)), s * (.5 + r * math.sin(a))) for r in (.32, .46)], fill=255, width=round(s * .085))
    out = Image.new("RGBA", (s, s), rgb8(color) + (0,))
    out.putalpha(image)
    return out.resize((size, size), Image.LANCZOS)


# ---- from the settings to the parts ----

def _text_width(text: str, size: float) -> int:
    return round(_font(text, size).getlength(text))


def prepare(w: dict, number: int) -> Widget:
    kind, style, size, x, y = KINDS[w["kind"]], w["style"], w["size"], w["x"], w["y"]
    images: dict[str, Image.Image] = {}
    parts: list[dict] = []

    def picture(name, image, cx=x, cy=y, **live):
        resource = f"widget_{number}_{name}"
        images[resource] = image
        parts.append({"part": "image", "resource": resource, "x": round(cx - image.width / 2), "y": round(cy - image.height / 2),
                      "width": image.width, "height": image.height, **live})

    def write(template, tokens, cx, cy, width, height, color):
        parts.append({"part": "text", "text": template, "tokens": list(tokens), "x": round(cx - width / 2), "y": round(cy - height * .75),
                      "width": round(width), "height": round(height * 1.5), "size": max(8, round(height)), "color": color})

    def arc(diameter, thickness, color, opacity=1.0, source=""):
        start, sweep = kind.sweep
        parts.append({"part": "arc", "x": round(x - size / 2), "y": round(y - size / 2), "side": size, "diameter": round(diameter, 1),
                      "thickness": round(thickness, 1), "color": color, "opacity": opacity, "start": start, "sweep": sweep, "source": source})

    def box(left, top, width, height, color, opacity=1.0, source="", radius=None):
        parts.append({"part": "box", "x": round(left), "y": round(top), "width": round(width), "height": round(height),
                      "radius": round(height / 2 if radius is None else radius), "color": color, "opacity": opacity, "source": source})

    icon = _icon(kind.icon, max(10, round(size * (.2 if style == "ring" else .95))), w["color"]) if w["icon"] and kind.icon else None
    whole = (size, size)
    if style == "dial":
        picture("dial", _dial_face(w))
        picture("needle", _needle(w), source=kind.source, start=kind.sweep[0], sweep=kind.sweep[1])
    elif style == "ring":
        thickness = max(3, size * .075)
        if w["opacity"]:
            box(x - size / 2, y - size / 2, size, size, w["background"], w["opacity"])
        arc(size - thickness - 4, thickness, w["color"], .24)
        arc(size - thickness - 4, thickness, w["color"], 1.0, kind.source)
        if icon:
            picture("icon", icon, cy=y - size * .235)
        write(kind.text, kind.tokens, x, y + size * (.045 if icon or w["label"] else 0), size * .78, size * (.27 if kind.chars < 5 else .23), w["text_color"])
        if w["label"]:
            write(w["label"].replace("%", "%%"), (), x, y + size * .29, size * .6, size * .13, w["text_color"])
    elif style == "bar":
        height, bar = max(12, size * .15), max(5, round(size * .07))
        left, top = x - size / 2, y + height * .35
        if icon:
            icon = icon.resize((round(height * 1.05),) * 2, Image.LANCZOS)
            picture("icon", icon, cx=left + icon.width / 2, cy=y - height * .6)
        text = kind.text + (" " + w["label"].replace("%", "%%") if w["label"] else "")
        write(text, kind.tokens, x + (height * .6 if icon else 0), y - height * .6, size - (height * 1.4 if icon else 0), height, w["text_color"])
        box(left, top, size, bar, w["color"], .24)
        box(left, top, size, bar, w["color"], 1.0, kind.source)
        whole = (size, round(height * 2.8))
    elif style == "moon":
        for i in range(MOON_FRAMES):
            picture(f"moon_{i}", _moon(w, i), frame=i)
    elif style == "slot":
        if w["opacity"]:
            box(x - size / 2, y - size / 2, size, size, w["background"], w["opacity"])
        write(SLOT_SAMPLE[w["kind"]], (), x, y, size * .84, size * .26, w["text_color"])
    else:  # text, pill and window
        text = kind.text + (" " + w["label"].replace("%", "%%") if w["label"] else "")
        extra = len(w["label"]) + 1 if w["label"] else 0
        width, height = (kind.chars + extra) * size * .58 + size * .3, round(size * 1.5)
        whole_width = round(width + (size * 1.05 if icon else 0) + (size * .5 if style != "text" else 0))
        if style == "window":
            picture("window", _window(whole_width, height, w))
        elif style == "pill" and w["opacity"]:
            box(x - whole_width / 2, y - height / 2, whole_width, height, w["background"], w["opacity"])
        if icon:
            picture("icon", icon, cx=x - whole_width / 2 + size * (.75 if style == "pill" else .5))
        write(text, kind.tokens, x + (size * .5 if icon else 0), y, width, size, w["text_color"])
        whole = (whole_width, height)
    return Widget(w, whole, parts, images)


def sample_text(part: dict) -> str:
    return part["text"] % tuple(TOKENS[t][1] for t in part["tokens"])


def draw(widget: Widget, canvas: Image.Image) -> None:
    """Paint the widget with sample data."""
    for p in widget.parts:
        amount = SOURCES[p["source"]][1] if p.get("source") else 1.0
        if p["part"] == "image":
            if p.get("frame") not in (None, MOON_FRAMES // 2):
                continue
            image = widget.images[p["resource"]]
            layer = Image.new("RGBA", canvas.size)
            layer.paste(image, (p["x"], p["y"]))
            if p.get("source"):
                center = (p["x"] + p["width"] / 2, p["y"] + p["height"] / 2)
                layer = layer.rotate(-(p["start"] + p["sweep"] * amount), Image.BICUBIC, center=center)
            canvas.alpha_composite(layer)
            continue
        layer = Image.new("RGBA", (canvas.width * 2, canvas.height * 2))
        d = ImageDraw.Draw(layer)
        if p["part"] == "text":
            text = sample_text(p)
            center = (2 * p["x"] + p["width"], 2 * p["y"] + p["height"])
            d.text(center, text, font=_font(text, p["size"] * 2.2), fill=rgb8(p["color"]) + (255,), anchor="mm")
        else:
            color = rgb8(p["color"]) + (round(p["opacity"] * 255),)
            if p["part"] == "box":
                right = p["x"] + max(p["width"] * amount, 2 * p["radius"] if p["source"] else 0)
                d.rounded_rectangle((2 * p["x"], 2 * p["y"], 2 * right - 1, 2 * (p["y"] + p["height"]) - 1), 2 * p["radius"], fill=color)
            else:
                cx, cy = 2 * p["x"] + p["side"], 2 * p["y"] + p["side"]
                r, t = p["diameter"], p["thickness"]
                first, last = p["start"], p["start"] + p["sweep"] * amount
                d.arc((cx - r - t, cy - r - t, cx + r + t, cy + r + t), first - 90, last - 90, fill=color, width=round(2 * t))
                if p["sweep"] < 360 or p["source"]:
                    for angle in (first, last):  # round ends
                        a = math.radians(angle)
                        ex, ey = cx + r * math.sin(a), cy - r * math.cos(a)
                        d.ellipse((ex - t, ey - t, ex + t, ey + t), fill=color)
        canvas.alpha_composite(layer.resize(canvas.size, Image.LANCZOS))


def schema() -> dict:
    """What the editor needs to know to offer and edit widgets."""
    return {
        "options": [{"name": o.name, "type": o.type, "default": o.default, "help": o.help, "low": o.low, "high": o.high,
                     "choices": list(o.choices)} for o in OPTIONS],
        "kinds": {name: {"styles": k.styles, "icon": bool(k.icon), "version": k.version, "app": bool(k.provider),
                         "defaults": {s: defaults(name, s) for s in k.styles}} for name, k in KINDS.items()},
        "sets": {name: check(items) for name, items in SETS.items()},
        "groups": {title: list(names) for title, names in GROUPS.items()},
        "limit": MAX_WIDGETS,
    }
