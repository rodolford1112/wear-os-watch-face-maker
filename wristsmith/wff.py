"""Writes the dial in the Watch Face Format, the XML that the watch understands.

Reference: https://developer.android.com/training/wearables/wff
"""

from __future__ import annotations

import re
from pathlib import Path
from xml.dom import minidom
from xml.sax.saxutils import escape

from .colors import CENTER, SCREEN
from . import motion, widgets
from .engine import SPOT_SIDE, FRAMES, Dial, snapshot

AXIS = {"x": "[ACCELEROMETER_ANGLE_X]", "y": "[ACCELEROMETER_ANGLE_Y]"}
POSE = f"(1 - abs(2 * fract(([ACCELEROMETER_ANGLE_XY] + 90) / 360) - 1)) * {FRAMES}"
HOUR_FORMAT = {"system": "SYNC_TO_DEVICE", "12": "12", "24": "24"}
FULL = f'x="0" y="0" width="{SCREEN}" height="{SCREEN}"'


def _ambient(alpha: float) -> str:
    return f'<Variant mode="AMBIENT" target="alpha" value="{round(alpha * 255)}"/>'


def _animation(op: dict) -> str:
    # The watch only reports the sensor about 15 times per second.
    # Without this, the light jumps from one reading to the next.
    return f'<Animation interpolation="EASE_OUT" duration="{op["smoothing"]:g}" fps="60"/>'


def _image(resource: str, box: str = FULL, attributes: str = "", inner: str = "") -> str:
    return f'<PartImage {box}{attributes}><Image resource="{resource}"/>{inner}</PartImage>'


def _spot_mask(op: dict, side: int) -> str:
    corner = round(CENTER - SPOT_SIDE / 2)
    step = op["travel"] / op["max_tilt"]
    transforms = ""
    for axis, invert, rest_tilt in (("x", op["invert_x"], 0), ("y", op["invert_y"], op["rest_tilt"])):
        direction = side * (-1 if invert else 1)
        expression = (f'{corner} + clamp(({AXIS[axis]} - ({rest_tilt})) * {direction * step:.3f}, '
                 f'-{op["travel"]}, {op["travel"]})')
        transforms += f'<Transform target="{axis}" value="{expression}">{_animation(op)}</Transform>'
    box = f'x="{corner}" y="{corner}" width="{SPOT_SIDE}" height="{SPOT_SIDE}"'
    return _image("spot", box, ' renderMode="MASK"', transforms)


def _sprite(s: dict, light: dict, mask: bool = False) -> str:
    moves = ""
    for target, formula in s["move"].items():
        expression = motion.for_watch(formula, light)
        # what follows the clock already moves smoothly, and easing would spoil the jump back to the start
        smooth = "" if motion.follows_clock(formula) else _animation(light)
        for name in ("scaleX", "scaleY") if target == "scale" else (target,):
            moves += f'<Transform target="{name}" value="{f"clamp({expression}, 0, 1) * 255" if target == "alpha" else expression}">{smooth}</Transform>'
    attributes = ' pivotX="0.5" pivotY="0.5"' + (f' angle="{s["angle"]}"' if s["angle"] else "") + (' renderMode="MASK"' if mask else "")
    return _image(s["resource"], f'x="{s["x"]}" y="{s["y"]}" width="{s["width"]}" height="{s["height"]}"', attributes, moves)


def _effects(m: Dial, place: str) -> str:
    light, out = m.cfg["light"], []
    for e in m.effects_at(place):
        name = e.sprites[0]["resource"].rsplit("_", 1)[0]
        mask = m.mask(e)
        out.append(f'<Group name="{name}" {FULL}>{_ambient(0)}{"".join(_sprite(s, light) for s in e.sprites)}{_sprite(mask, light, True) if mask else ""}</Group>')
    return "".join(out)


def _floating(m: Dial) -> str:
    light, parts = m.cfg["light"], []
    for layer in m.floating():
        parts.append(_sprite(layer.sprite, light))
        if layer.lit:
            parts.append(f'<Group name="{layer.shape["resource"]}" {FULL}>{_sprite(layer.shape, light)}{_spot_mask(light, 1)}</Group>')
    return "".join(parts) + (_image("numerals") if m.numerals else "")


def _top(m: Dial) -> str:
    parts = "".join(_sprite(layer.sprite, m.cfg["light"]) for layer in m.floating("top"))
    return f'<Group name="top" {FULL}>{_ambient(m.cfg["ambient"]["art"])}{parts}</Group>' if parts else ""


def _art(m: Dial) -> str:
    op = m.cfg["light"]
    parts = [_image("frame_0")]
    if op["effect"] == "holo":
        # Each frame fades in over the previous one; the last repeats the first to close the loop.
        for i in range(1, FRAMES + 1):
            alpha = f'<Transform target="alpha" value="clamp({POSE} - {i - 1}, 0, 1) * 255">{_animation(op)}</Transform>'
            parts.append(_image(f"frame_{i % FRAMES}", FULL, ' alpha="0"', alpha))
    for name, layer, side in (("lit_background", m.lit_background, -1), ("lit", m.lit, 1)):
        if layer:
            parts.append(f'<Group name="{name}" {FULL}>{_image(name)}{_spot_mask(op, side)}</Group>')
    return f'<Group name="art" {FULL}>{_ambient(m.cfg["ambient"]["art"])}{"".join(parts)}{_effects(m, "background")}{_floating(m)}</Group>'


TEXT = {
    "date": ("%s %s", ("DAY_OF_WEEK_S", "DAY")),
    "battery": ("%s%%", ("BATTERY_PERCENT",)),
    "steps": ("%s", ("STEP_COUNT",)),
}


def _info(m: Dial) -> str:
    op = m.cfg["info"]
    parts = []
    for kind, x, width in m.pills():
        box = f'x="{x}" y="{op["y"] - 15}" width="{width}" height="30"'
        template, sources = TEXT[kind]
        if kind == "steps" and op["steps_text"]:
            template += " " + escape(op["steps_text"]).replace("%", "%%")
        parameters = "".join(f'<Parameter expression="[{f}]"/>' for f in sources)
        if op["opacity"]:
            color = f'#{round(op["opacity"] * 255):02X}{op["background"][1:].upper()}'
            parts.append(
                f'<PartDraw {box}><RoundRectangle x="0" y="0" width="{width}" height="30" '
                f'cornerRadiusX="15" cornerRadiusY="15"><Fill color="{color}"/></RoundRectangle></PartDraw>')
        parts.append(
            f'<PartText {box}><Text align="CENTER"><Font family="SYNC_TO_DEVICE" size="19" weight="BOLD" '
            f'color="#FF{op["color"][1:].upper()}"><Upper><Template>{template}{parameters}</Template></Upper></Font></Text></PartText>')
    if not parts:
        return ""
    return f'<Group name="info" {FULL}>{_ambient(0)}{"".join(parts)}</Group>'


def _argb(color: str, opacity: float = 1.0) -> str:
    return f"#{round(opacity * 255):02X}{color[1:].upper()}"


def _live_text(p: dict, template: str = "", expressions: tuple[str, ...] = ()) -> str:
    template = template or p["text"]
    parameters = "".join(f'<Parameter expression="{e}"/>' for e in expressions or [widgets.TOKENS[t][0] for t in p["tokens"]])
    words = f"<Template>{escape(template)}{parameters}</Template>" if parameters else escape(template.replace("%%", "%"))
    return (f'<PartText x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}"><Text align="CENTER">'
            f'<Font family="SYNC_TO_DEVICE" size="{p["size"]}" weight="BOLD" color="{_argb(p["color"])}">'
            f'<Upper>{words}</Upper></Font></Text></PartText>')


def _arc(p: dict, amount: str = "") -> str:
    middle = p["side"] / 2
    end = f'{p["start"]} + {p["sweep"]} * ({amount})'
    live = f'<Transform target="endAngle" value="{end}"/>' if amount else ""
    return (f'<PartDraw x="{p["x"]}" y="{p["y"]}" width="{p["side"]}" height="{p["side"]}"><Arc centerX="{middle:g}" centerY="{middle:g}" '
            f'width="{p["diameter"]:g}" height="{p["diameter"]:g}" startAngle="{p["start"]}" endAngle="{p["start"] + p["sweep"]}">'
            f'<Stroke color="{_argb(p["color"], p["opacity"])}" thickness="{p["thickness"]:g}" cap="ROUND"/>{live}</Arc></PartDraw>')


def _box(p: dict, amount: str = "") -> str:
    # A live bar never gets narrower than its round ends.
    live = f'<Transform target="width" value="max({2 * p["radius"]}, {p["width"]} * ({amount}))"/>' if amount else ""
    size = f'width="{p["width"]}" height="{p["height"]}"'
    return (f'<PartDraw x="{p["x"]}" y="{p["y"]}" {size}><RoundRectangle x="0" y="0" {size} cornerRadiusX="{p["radius"]}" '
            f'cornerRadiusY="{p["radius"]}"><Fill color="{_argb(p["color"], p["opacity"])}"/>{live}</RoundRectangle></PartDraw>')


def _part(p: dict) -> str:
    amount = widgets.SOURCES[p["source"]][0] if p.get("source") else ""
    if p["part"] == "text":
        return _live_text(p)
    if p["part"] == "arc":
        return _arc(p, amount)
    if p["part"] == "box":
        return _box(p, amount)
    box, attributes, live = f'x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}"', "", ""
    if amount:
        attributes = ' pivotX="0.5" pivotY="0.5"'
        live = f'<Transform target="angle" value="{p["start"]} + {p["sweep"]} * ({amount})"/>'
    elif "frame" in p:
        attributes = ' alpha="0"'
        live = f'<Transform target="alpha" value="floor([MOON_PHASE_POSITION] / 2) == {p["frame"]} ? 255 : 0"/>'
    return _image(p["resource"], box, attributes, live)


def _slot(w: widgets.Widget, number: int, ambient: str) -> str:
    """A space that an app fills. On the watch, a long press lets people pick another app."""
    op, size = w.cfg, w.cfg["size"]
    here = f'x="0" y="0" width="{size}" height="{size}"'
    plate = "".join(_box({**p, "x": 0, "y": 0}) for p in w.parts if p["part"] == "box")
    line = {"x": round(size * .08), "width": round(size * .84), "tokens": [], "color": op["text_color"]}

    def words(name, middle, height, color=op["text_color"]):
        return _live_text({**line, "color": color, "size": round(size * height), "y": round(size * (middle - height * .75)),
                           "height": round(size * height * 1.5)}, "%s", (f"[COMPLICATION.{name}]",))

    def either(name, test, yes, no):
        return (f'<Condition><Expressions><Expression name="{name}">{escape(test)}</Expression></Expressions>'
                f'<Compare expression="{name}">{yes}</Compare><Default>{no}</Default></Condition>')

    text = either("has_title", "[COMPLICATION.TITLE] != null", words("TITLE", .32, .17, op["color"]) + words("TEXT", .56, .25), words("TEXT", .5, .26))
    track = {"x": 0, "y": 0, "side": size, "diameter": round(size * .88, 1), "thickness": round(size * .07, 1), "color": op["color"],
             "opacity": .24, "start": -135, "sweep": 270}
    value = "[COMPLICATION.RANGED_VALUE_VALUE]", "[COMPLICATION.RANGED_VALUE_MIN]", "[COMPLICATION.RANGED_VALUE_MAX]"
    amount = "clamp(({0} - {1}) / ({2} - {1}), 0, 1)".format(*value)
    ring = _arc(track) + _arc({**track, "opacity": 1.0}, amount) + either("has_text", "[COMPLICATION.TEXT] != null", words("TEXT", .5, .24), _box({**line, "x": 0, "y": 0, "width": 1, "height": 1, "radius": 0, "opacity": 0}))
    inner = f'x="{round(size * .25)}" y="{round(size * .25)}" width="{round(size * .5)}" height="{round(size * .5)}"'
    icon = f'<PartImage {inner} tintColor="{_argb(op["color"])}"><Image resource="[COMPLICATION.MONOCHROMATIC_IMAGE]"/></PartImage>'
    photo = f'<PartImage {inner}><Image resource="[COMPLICATION.SMALL_IMAGE]"/></PartImage>'
    provider = w.kind.provider
    first = {"APP_SHORTCUT": "SMALL_IMAGE", "FAVORITE_CONTACT": "SMALL_IMAGE", "EMPTY": "EMPTY"}.get(provider, "SHORT_TEXT")
    looks = {"SHORT_TEXT": text, "RANGED_VALUE": ring, "MONOCHROMATIC_IMAGE": icon, "SMALL_IMAGE": photo}
    return (
        f'<ComplicationSlot slotId="{number}" supportedTypes="{" ".join(looks)} EMPTY" x="{round(op["x"] - size / 2)}" '
        f'y="{round(op["y"] - size / 2)}" width="{size}" height="{size}">{ambient}<BoundingOval {here}/>'
        f'<DefaultProviderPolicy defaultSystemProvider="{provider}" defaultSystemProviderType="{first}"/>'
        + "".join(f'<Complication type="{kind}">{plate}{look}</Complication>' for kind, look in looks.items())
        + '<Complication type="EMPTY"/></ComplicationSlot>')


def _widgets(m: Dial) -> str:
    ambient, out = _ambient(m.cfg["ambient"]["widgets"]), []
    for i, w in enumerate(m.widgets):
        if w.kind.provider:
            out.append(_slot(w, i, ambient))
            continue
        parts = "".join(map(_part, w.parts))
        if w.kind.version > 1:  # without location or internet there is no weather to show
            nothing = "".join(_part({**p, "text": "--", "tokens": []} if p.get("tokens") else p) for p in w.parts if not p.get("source"))
            parts = (f'<Condition><Expressions><Expression name="has_weather_{i}">[WEATHER.IS_AVAILABLE]</Expression></Expressions>'
                     f'<Compare expression="has_weather_{i}">{parts}</Compare><Default>{nothing}</Default></Condition>')
        out.append(f'<Group name="widget_{i}" {FULL}>{ambient}{parts}</Group>')
    return "".join(out)


def _digital_font(m: Dial) -> str:
    chars = "".join(
        f'<Character name="{c}" resource="{_digit_name(c)}" width="{i.width}" height="{i.height}"/>'
        for c, i in m.digits.items())
    return f'<BitmapFonts><BitmapFont name="digits">{chars}</BitmapFont></BitmapFonts>'


def _digit_name(char: str) -> str:
    return "digit_" + ("colon" if char == ":" else char)


def _digital(m: Dial) -> str:
    op = m.cfg["time"]
    height = m.digits["0"].height
    return (
        f'<DigitalClock x="{round(op["x"] - CENTER)}" y="{round(op["y"] - height / 2)}" width="{SCREEN}" height="{height}">'
        f'{_ambient(m.cfg["ambient"]["time"])}'
        f'<TimeText format="hh:mm" hourFormat="{HOUR_FORMAT[op["format"]]}" align="CENTER" x="0" y="0" '
        f'width="{SCREEN}" height="{height}"><BitmapFont family="digits" size="{height}"/></TimeText></DigitalClock>')


def _analog(m: Dial) -> str:
    brightness = m.cfg["ambient"]["time"]
    parts = []
    for name, tag, extra in (("hour", "HourHand", ""), ("minute", "MinuteHand", ""),
                             ("second", "SecondHand", '<Sweep frequency="15"/>')):
        if name not in m.hands:
            continue
        p = m.hands[name]
        width, height = p.image.size
        parts.append(
            f'<{tag} resource="hand_{name}" x="{round(CENTER - width / 2)}" y="{round(CENTER - p.pivot)}" '
            f'width="{width}" height="{height}" pivotX="0.5" pivotY="{p.pivot / height:.4f}">'
            f'{_ambient(0 if name == "second" else brightness)}{extra}</{tag}>')
    center = f'x="{round(CENTER) - 17}" y="{round(CENTER) - 17}" width="34" height="34"'
    return f'<AnalogClock {FULL}>{"".join(parts)}</AnalogClock>' + _image("cap", center, "", _ambient(brightness))


def xml(m: Dial) -> str:
    text = (
        f'<WatchFace width="{SCREEN}" height="{SCREEN}" clipShape="CIRCLE">'
        f'<Metadata key="CLOCK_TYPE" value="{"ANALOG" if m.analog else "DIGITAL"}"/>'
        f'<Metadata key="PREVIEW_TIME" value="10:08:32"/>'
        f'{_digital_font(m) if m.digital else ""}'
        f'<Scene backgroundColor="#FF000000">{_art(m)}{_effects(m, "under")}{_info(m)}{_widgets(m)}'
        f'{_digital(m) if m.digital else ""}{_analog(m) if m.analog else ""}{_top(m)}{_effects(m, "over")}</Scene></WatchFace>')
    pretty = minidom.parseString(text).toprettyxml(indent="  ", encoding="utf-8").decode()
    # the indentation must not become part of the text shown on the watch
    return re.sub(r"<(Template|Upper)>.*?</\1>", lambda t: re.sub(r"\s*\n\s*", "", t[0]), pretty, flags=re.S)


def version(m: Dial) -> int:
    """Lowest version of the format that has everything the dial uses."""
    return max([1, *(w.kind.version for w in m.widgets)])


def _permissions(m: Dial) -> str:
    if not any(w.cfg["kind"] == "heart_rate" for w in m.widgets):
        return ""
    # Wear OS 6 split the sensor permission by type of data.
    return ('  <uses-permission android:name="android.permission.BODY_SENSORS" android:maxSdkVersion="35"/>\n'
            '  <uses-permission android:name="android.permission.health.READ_HEART_RATE"/>\n')


INFO = """<?xml version="1.0" encoding="utf-8"?>
<WatchFaceInfo>
  <Preview value="@drawable/preview"/>
  <Category value="CATEGORY_EMPTY"/>
  <AvailableInRetail value="false"/>
  <MultipleInstancesAllowed value="false"/>
  <Editable value="{editable}"/>
</WatchFaceInfo>
"""

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{package}" android:versionCode="1" android:versionName="1.0">
  <uses-sdk android:minSdkVersion="{sdk}" android:targetSdkVersion="34"/>
  <uses-feature android:name="android.hardware.type.watch"/>
{permissions}  <application android:label="@string/app_name" android:icon="@drawable/preview" android:hasCode="false">
    <meta-data android:name="com.google.android.wearable.standalone" android:value="true"/>
    <property android:name="com.google.wear.watchface.format.version" android:value="{version}"/>
  </application>
</manifest>
"""


def package(cfg: dict) -> str:
    return f'{cfg["general"]["package"]}.{cfg["general"]["id"]}'


def export(m: Dial, folder: Path) -> None:
    """Write the Android project: images, XML and manifest."""
    images = folder / "res" / "drawable-nodpi"
    for sub in (images, folder / "res" / "raw", folder / "res" / "xml", folder / "res" / "values"):
        sub.mkdir(parents=True, exist_ok=True)
    for name, image in resources(m).items():
        image.save(images / f"{name}.png")
    snapshot(m).save(images / "preview.png")
    (folder / "res/raw/watchface.xml").write_text(xml(m), "utf-8")
    (folder / "res/xml/watch_face_info.xml").write_text(INFO.format(editable=str(any(w.kind.provider for w in m.widgets)).lower()), "utf-8")
    name = escape(m.cfg["general"]["name"]).replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    if name[0] in "@?":
        name = "\\" + name
    (folder / "res/values/strings.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n<resources><string name="app_name">{name}</string></resources>\n', "utf-8")
    (folder / "AndroidManifest.xml").write_text(MANIFEST.format(package=package(m.cfg), sdk=32 + version(m), version=version(m), permissions=_permissions(m)), "utf-8")


def resources(m: Dial) -> dict:
    """Name and image of every layer. The editor and the preview use the same names."""
    layers = {f"frame_{i}": q for i, q in enumerate(m.frames)}
    for name in ("lit", "lit_background", "spot", "cap", "numerals"):
        if getattr(m, name):
            layers[name] = getattr(m, name)
    layers.update({_digit_name(c): i for c, i in m.digits.items()})
    layers.update({f"hand_{n}": p.image for n, p in m.hands.items()})
    masks = {mask["resource"] for e in m.effects if (mask := m.mask(e))}
    for layer in m.layers:
        layers.update({name: image for name, image in layer.images.items() if name == layer.sprite["resource"] or layer.lit or name in masks})
    for e in m.effects:
        layers.update(e.images)
    layers.update(m.masks())
    for w in m.widgets:
        layers.update(w.images)
    return layers
