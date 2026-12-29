"""Writes the dial in the Watch Face Format, the XML that the watch understands.

Reference: https://developer.android.com/training/wearables/wff
"""

from __future__ import annotations

from pathlib import Path
from xml.dom import minidom
from xml.sax.saxutils import escape

from .colors import CENTER, SCREEN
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
    return f'<Group name="art" {FULL}>{_ambient(m.cfg["ambient"]["art"])}{"".join(parts)}</Group>'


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
        f'<DigitalClock x="0" y="{round(op["y"] - height / 2)}" width="{SCREEN}" height="{height}">'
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
        f'<Scene backgroundColor="#FF000000">{_art(m)}{_info(m)}'
        f'{_digital(m) if m.digital else ""}{_analog(m) if m.analog else ""}</Scene></WatchFace>')
    return minidom.parseString(text).toprettyxml(indent="  ", encoding="utf-8").decode()


INFO = """<?xml version="1.0" encoding="utf-8"?>
<WatchFaceInfo>
  <Preview value="@drawable/preview"/>
  <Category value="CATEGORY_EMPTY"/>
  <AvailableInRetail value="false"/>
  <MultipleInstancesAllowed value="false"/>
  <Editable value="false"/>
</WatchFaceInfo>
"""

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{package}" android:versionCode="1" android:versionName="1.0">
  <uses-sdk android:minSdkVersion="33" android:targetSdkVersion="34"/>
  <uses-feature android:name="android.hardware.type.watch"/>
  <application android:label="@string/app_name" android:icon="@drawable/preview" android:hasCode="false">
    <meta-data android:name="com.google.android.wearable.standalone" android:value="true"/>
    <property android:name="com.google.wear.watchface.format.version" android:value="1"/>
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
    (folder / "res/xml/watch_face_info.xml").write_text(INFO, "utf-8")
    name = escape(m.cfg["general"]["name"]).replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    if name[0] in "@?":
        name = "\\" + name
    (folder / "res/values/strings.xml").write_text(
        f'<?xml version="1.0" encoding="utf-8"?>\n<resources><string name="app_name">{name}</string></resources>\n', "utf-8")
    (folder / "AndroidManifest.xml").write_text(MANIFEST.format(package=package(m.cfg)), "utf-8")


def resources(m: Dial) -> dict:
    """Name and image of every layer. The editor and the preview use the same names."""
    layers = {f"frame_{i}": q for i, q in enumerate(m.frames)}
    for name in ("lit", "lit_background", "spot", "cap"):
        if getattr(m, name):
            layers[name] = getattr(m, name)
    layers.update({_digit_name(c): i for c, i in m.digits.items()})
    layers.update({f"hand_{n}": p.image for n, p in m.hands.items()})
    return layers
