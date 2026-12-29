"""Every option of a dial, in one place.

TOML validation, the editor form and docs/options.md all come from here. To
create an option, declare it in this list and use it in the engine.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from .i18n import UserError

DRAWN_FONTS = ("gothic", "marker", "brush", "round")
TTF_FONTS = (
    "anton", "audiowide", "bangers", "bungee", "cinzel", "limelight",
    "orbitron", "pirata", "pixel", "rajdhani", "russo", "rye",
)
FONTS = TTF_FONTS + DRAWN_FONTS
FINISHES = ("plain", "metal", "chrome", "hollow", "striped", "neon", "holo", "stars")
HANDS = (
    "classic", "baton", "blade", "sword", "leaf", "cathedral",
    "skeleton", "breguet", "arrow", "mercedes", "syringe", "neon",
    "dauphine", "alpha", "lance", "spade", "louis", "plongeur", "snowflake",
    "pencil", "cutout", "obelisk", "ladder", "hourglass", "lightning", "crescent",
    "pixel", "wave", "circuit", "feather", "beads", "trident",
)
SECONDS = ("none", "thin", "crosshair", "lollipop", "arrow", "needle", "paddle", "ring", "star", "moon")
BACKGROUNDS = (
    "sunburst", "solid", "gradient", "vinyl", "guilloche",
    "carbon", "honeycomb", "dots", "stars",
    "brushed", "clous", "geneva", "waves", "marble",
    "nebula", "topographic", "mosaic", "sunset", "wood", "image",
)
TICKS = ("none", "lines", "hours", "dots", "railroad", "diver", "numbers", "sector", "triangles", "segments")


@dataclass(frozen=True)
class Option:
    name: str
    type: str  # text, file, color, number, integer, switch, choice, font, positions
    default: Any
    help: str
    low: float | None = None
    high: float | None = None
    choices: tuple[str, ...] = ()


def _num(name, default, low, high, help):
    return Option(name, "integer" if isinstance(default, int) else "number", default, help, low, high)


def _color(name, default, help):
    return Option(name, "color", default, help)


def _choice(name, default, choices, help):
    return Option(name, "choice", default, help, choices=choices)


def _switch(name, default, help):
    return Option(name, "switch", default, help)


SECTIONS: dict[str, tuple[Option, ...]] = {
    "general": (
        Option("name", "text", "My watch face", "Name shown in the list on the watch."),
        Option("id", "text", "my_watch_face", "Identifier: lowercase letters, digits and _."),
        Option("package", "text", "com.wristsmith", "Android package prefix. Change it if you plan to distribute."),
    ),
    "art": (
        Option("file", "file", "", "Main picture (PNG, WebP or JPG). Empty: background only."),
        _num("size", 380, 40, 800, "Longest side of the artwork, in pixels. The screen has 480."),
        _num("x", 0, -240, 240, "Moves the artwork right (+) or left (-)."),
        _num("y", 0, -240, 240, "Moves the artwork down (+) or up (-)."),
        _choice("crop", "none", ("none", "circle"), "Cuts the artwork to a circle."),
        _switch("remove_background", False, "Erases a plain backdrop, based on the color of the image corners."),
        _num("tolerance", 12, 1, 120, "How much the backdrop color may vary while being erased."),
        _num("brightness", 1.0, 0.2, 2.5, "Multiplies the light without blowing out the highlights."),
        _num("contrast", 1.0, 0.3, 2.5, "Contrast of the artwork."),
        _num("saturation", 1.0, 0.0, 2.5, "Color intensity. 0 is black and white."),
        _num("darken_neutrals", 0.0, 0.0, 1.0, "Darkens only the grays, so the colors stand out."),
        _num("shadow", 0.9, 0.0, 1.0, "Shadow of the artwork on the background."),
    ),
    "background": (
        _choice("style", "sunburst", BACKGROUNDS, "Background design."),
        _color("color", "#ffdb99", "Main background color."),
        _color("color2", "#14161f", "Second color, for the designs that use two."),
        Option("image", "file", "", "Background picture, when the style is \"image\"."),
        _num("brightness", 1.0, 0.1, 2.5, "Light of the background."),
        _choice("ticks", "lines", TICKS, "Minute marks around the screen."),
        _color("tick_color", "#ffd678", "Color of the marks."),
    ),
    "light": (
        _choice("effect", "soft", ("none", "soft", "holo"),
                "soft: a gentle light follows your wrist. holo: the colors change with your wrist."),
        _color("color", "#ffe2a0", "Tint of the soft light."),
        _num("strength", 1.4, 1.0, 2.5, "Brightness where the light falls."),
        _num("shade", 0.74, 0.1, 1.0, "Brightness where the light does not fall."),
        _num("size", 205, 60, 330, "Size of the pool of light."),
        _num("travel", 170, 0, 240, "How many pixels the light moves away from the center."),
        _num("max_tilt", 40, 10, 90, "Tilt, in degrees, that takes the light to its limit."),
        _num("rest_tilt", 25, -60, 60, "Natural tilt of the wrist when you read the time."),
        _choice("on_background", "opposite", ("opposite", "together", "still"),
                "Light on the background: opposite to the artwork, together with it, or none."),
        _switch("invert_x", False, "Swaps left and right, if the light moves the wrong way."),
        _switch("invert_y", False, "Swaps up and down."),
        _num("smoothing", 0.35, 0.05, 1.5, "Seconds the light takes to glide to a new position."),
        _num("holo_neutrals", 0.5, 0.0, 1.0, "Holo: how much the weak colors change too."),
        _num("holo_rainbow", 1.0, 0.0, 2.0, "Holo: strength of the rainbow on bright areas."),
    ),
    "time": (
        _choice("type", "hands", ("hands", "digital", "both"), "How to show the time."),
        Option("font", "font", "anton", "Font of the digital time: one from the list or the path of a .ttf."),
        _num("size", 56, 20, 170, "Height of the digits."),
        _num("x", 240, 20, 460, "Horizontal center of the digital time."),
        _num("y", 112, 20, 460, "Vertical center of the digital time."),
        _choice("finish", "chrome", FINISHES, "Finish of the digits."),
        _color("color", "#f6cd50", "Color of the digits."),
        _color("color2", "#96501e", "Second color of the digits."),
        _color("outline", "#0e0a06", "Color of the outline."),
        _num("outline_width", 4.0, 0.0, 10.0, "Thickness of the outline."),
        _choice("format", "system", ("system", "12", "24"), "12 or 24 hours, or whatever the watch uses."),
    ),
    "hands": (
        _choice("style", "classic", HANDS, "Design of the hands."),
        _color("color", "#eef1f6", "Color of the light side."),
        _color("color2", "#8e96a6", "Color of the dark side."),
        _color("lume", "#ffffff", "Color of the luminous filling."),
        _color("accent", "#e12d23", "Color of the second hand and the center."),
        _choice("seconds", "thin", SECONDS, "Design of the second hand."),
        _num("length", 1.0, 0.6, 1.2, "Length of the hands."),
        _num("width", 1.0, 0.5, 2.0, "Width of the hands."),
    ),
    "numerals": (
        _choice("show", "none", ("none", "arabic", "roman"), "Numerals on the dial."),
        _choice("which", "quarters", ("quarters", "all"), "Only 12, 3, 6 and 9, or all twelve hours."),
        Option("font", "font", "cinzel", "Font of the numerals."),
        _num("size", 46, 12, 110, "Height of the numerals."),
        _num("distance", 193, 60, 225, "Distance from the numerals to the center."),
        _choice("finish", "metal", FINISHES, "Finish of the numerals."),
        _color("color", "#f0cd78", "Color of the numerals."),
        _color("color2", "#5a4020", "Second color of the numerals."),
        _color("outline", "#1c1814", "Color of the outline."),
        _num("outline_width", 4.0, 0.0, 10.0, "Thickness of the outline."),
        _num("max_width", 78, 20, 160, "Numerals wider than this are squeezed."),
        _choice("disc", "none", ("none", "dark", "pale"), "Places each numeral inside a disc."),
        _num("disc_radius", 28, 12, 50, "Size of the disc."),
        _color("disc_color", "#ceac58", "Color of the disc rim."),
        Option("positions", "positions", {}, "Moves single numerals. Example: { 6 = [240, 373] }."),
    ),
    "info": (
        _switch("date", True, "Shows the weekday and the day."),
        _switch("battery", True, "Shows the battery."),
        _switch("steps", False, "Shows the steps of the day."),
        Option("steps_text", "text", "steps", "Word after the number of steps. Can be empty."),
        _num("x", 240, 20, 460, "Horizontal center of the information."),
        _num("y", 417, 20, 460, "Vertical center of the information."),
        _num("gap", 8, 0, 200, "Space between the items. Increase it to fit the 6 in the middle."),
        _color("color", "#ffe9b0", "Color of the text."),
        _color("background", "#0a0c14", "Color of the pill behind the text."),
        _num("opacity", 0.8, 0.0, 1.0, "Opacity of the pill. 0 leaves only the text."),
    ),
    "ambient": (
        _num("art", 0.22, 0.0, 1.0, "Brightness of the artwork on the always-on screen."),
        _num("time", 0.65, 0.1, 1.0, "Brightness of the time on the always-on screen."),
        _num("widgets", 0.35, 0.0, 1.0, "Brightness of the widgets on the always-on screen."),
    ),
}


def defaults() -> dict[str, Any]:
    return {**{
        section: {o.name: dict(o.default) if isinstance(o.default, dict) else o.default for o in options}
        for section, options in SECTIONS.items()
    }, "layers": [], "effects": [], "widgets": []}


def similar(name: str, valid) -> UserError | None:
    close = difflib.get_close_matches(name, list(valid), 1)
    return UserError('Did you mean "{name}"?', name=close[0]) if close else None


def check_value(section: str, option: Option, value: Any) -> Any:
    where = f"[{section}] {option.name}"
    if option.type in ("number", "integer"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise UserError("{where}: expected a number, got {value}.", where=where, value=repr(value))
        if not option.low <= value <= option.high:
            raise UserError("{where}: use {low} to {high} (got {value}).", where=where,
                            low=f"{option.low:g}", high=f"{option.high:g}", value=f"{value:g}")
        return round(value) if option.type == "integer" else float(value)
    if option.type == "switch":
        if not isinstance(value, bool):
            raise UserError("{where}: use true or false.", where=where)
        return value
    if option.type == "positions":
        return _check_positions(where, value)
    if not isinstance(value, str):
        raise UserError("{where}: expected text in quotes.", where=where)
    if option.type == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise UserError('{where}: write the color as "#rrggbb" (got {value}).', where=where, value=repr(value))
    if option.type == "choice" and value not in option.choices:
        raise UserError("{where}: choose one of {choices}.", similar(value, option.choices),
                        where=where, choices=", ".join(option.choices))
    if option.type == "font" and value not in FONTS and not value.lower().endswith((".ttf", ".otf")):
        raise UserError("{where}: unknown font {value}.", similar(value, FONTS), where=where, value=repr(value))
    return value


def _check_positions(where: str, value: Any) -> dict[str, list[int]]:
    if not isinstance(value, dict):
        raise UserError("{where}: use the format {example}.", where=where, example="{ 6 = [240, 373] }")
    checked = {}
    for hour, point in value.items():
        is_point = isinstance(point, (list, tuple)) and len(point) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in point)
        if str(hour) not in {str(h) for h in range(1, 13)} or not is_point:
            raise UserError("{where}: each hour (1 to 12) takes [x, y]. Problem at {hour}.", where=where, hour=repr(hour))
        checked[str(hour)] = [round(v) for v in point]
    return checked


def check_items(section: str, options: tuple[Option, ...], items: Any, limit: int, usual) -> list[dict[str, Any]]:
    """Validate a list written as [[section]] blocks. usual(item, where) gives the values that are missing."""
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise UserError("Write each one under its own [[{section}]] line.", section=section)
    if len(items) > limit:
        raise UserError("Too many [[{section}]]: the limit is {limit}.", section=section, limit=limit)
    by_name, checked = {o.name: o for o in options}, []
    for number, item in enumerate(items, 1):
        where = f"{section} {number}"
        for name in item:
            if name not in by_name:
                raise UserError("[{section}] has no option {name}.", similar(name, by_name), section=where, name=repr(name))
        whole = usual(item, where)
        whole.update({name: check_value(where, by_name[name], value) for name, value in item.items()})
        checked.append(whole)
    return checked


def check(data: dict[str, Any]) -> dict[str, Any]:
    """Fill in the missing values and refuse whatever does not exist."""
    from . import effects, layers, widgets  # they need the types declared here

    lists = {"layers": layers, "effects": effects, "widgets": widgets}
    cfg = defaults()
    for section, values in data.items():
        if section in lists:
            cfg[section] = lists[section].check(values)
            continue
        if section not in SECTIONS:
            raise UserError("Unknown section: [{section}].", similar(section, (*SECTIONS, *lists)), section=section)
        if not isinstance(values, dict):
            raise UserError("[{section}] must be a section, with options inside.", section=section)
        by_name = {o.name: o for o in SECTIONS[section]}
        for name, value in values.items():
            if name not in by_name:
                raise UserError("[{section}] has no option {name}.", similar(name, by_name), section=section, name=repr(name))
            cfg[section][name] = check_value(section, by_name[name], value)
    general = cfg["general"]
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,60}", general["id"]):
        raise UserError("[general] id: start with a lowercase letter and use only lowercase letters, digits and _.")
    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", general["package"]):
        raise UserError('[general] package: use something like "com.yourname".')
    if not general["name"].strip():
        raise UserError("[general] name: cannot be empty.")
    return cfg


def widgets_intro(widgets) -> list[str]:
    lines = [
        "## Widgets", "",
        "Add as many as you like (up to 24), each under its own `[[widgets]]` line:", "",
        "```toml", "[[widgets]]", 'kind = "heart_rate"', 'style = "ring"', "x = 128", "y = 240", 'color = "#ff5a5f"', "```", "",
        "| Kind | Styles | Needs |", "|---|---|---|"]
    for name, kind in widgets.KINDS.items():
        needs = "an app on the watch" if kind.provider else "Wear OS 5" if kind.version > 1 else ""
        lines.append(f"| `{name}` | {', '.join(f'`{s}`' for s in kind.styles)} | {needs} |")
    return [*lines, "", "`size`, `opacity` and the colors start with different values depending on the style.", ""]


def layers_intro() -> list[str]:
    return [
        "## Layers", "",
        "Extra pictures, up to 6, each under its own `[[layers]]` line. The first ones stay below the last ones:", "",
        "```toml", "[[layers]]", 'file = "art/city.webp"', "size = 520", "depth = -14", "",
        "[[layers]]", 'file = "art/hero.webp"', "size = 360", "depth = 22", "```", "",
        "With opposite depths, the picture in front separates from the one behind when you move your wrist.", ""]


def effects_intro(effects) -> list[str]:
    lines = [
        "## Effects", "",
        "Up to 5 at once, each under its own `[[effects]]` line:", "",
        "```toml", "[[effects]]", 'kind = "glare"', 'place = "over"', "opacity = 0.4", "```", "",
        "| Kind | What it looks like | Options it uses |", "|---|---|---|"]
    for name, kind in effects.KINDS.items():
        lines.append(f"| `{name}` | {kind.paint.__doc__} | {', '.join(f'`{u}`' for u in kind.uses)} |")
    return [*lines, "", "All of them use `on`, `place` and `opacity`. The colors and the strength start with different values depending on the kind.",
            "The more things move, the more battery the watch uses. Effects rest while the always-on screen is showing.", ""]


def markdown_table() -> str:
    """Contents of docs/options.md."""
    from . import effects, layers, widgets

    lines = [
        "# Options", "",
        "This page is generated by the program itself (`python -m wristsmith options`).",
        "The screen is 480 × 480 and its center is at (240, 240).", "",
    ]
    for section, options in (*SECTIONS.items(), ("[layers]", layers.OPTIONS), ("[effects]", effects.OPTIONS), ("[widgets]", widgets.OPTIONS)):
        if section[0] == "[":
            lines += {"[layers]": layers_intro, "[effects]": lambda: effects_intro(effects), "[widgets]": lambda: widgets_intro(widgets)}[section]()
        lines += [f"## `[{section}]`", "", "| Option | Default | Values | What it does |", "|---|---|---|---|"]
        for o in options:
            if o.type in ("number", "integer"):
                values = f"{o.low:g} to {o.high:g}"
            elif o.type == "switch":
                values = "`true`, `false`"
            elif o.type == "font":
                values = ", ".join(f"`{f}`" for f in FONTS) + " or a `.ttf`"
            else:
                values = ", ".join(f"`{c}`" for c in o.choices) or {
                    "color": "`#rrggbb`", "file": "path", "text": "text", "positions": "`{ hour = [x, y] }`"}[o.type]
            default = str(o.default).lower() if o.type == "switch" else o.default
            default = "" if default in ("", {}) else f"`{default}`"
            lines.append(f"| `{o.name}` | {default} | {values} | {o.help} |")
        lines.append("")
    return "\n".join(lines)
