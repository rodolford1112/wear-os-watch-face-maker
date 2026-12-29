import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from wristsmith import config, engine, options, wff, widgets
from wristsmith.i18n import UserError

# https://developer.android.com/reference/wear-os/wff/common/attributes/source-type
# Google's validator does not look at these names, so a typo would only show up on the watch.
VERSION_1 = set("""SECOND SECOND_Z MINUTE HOUR_0_23 DAY DAY_OF_YEAR DAY_OF_WEEK DAY_OF_WEEK_F DAY_OF_WEEK_S MONTH MONTH_S YEAR
    WEEK_IN_YEAR TIMEZONE_ABB AMPM_STRING MOON_PHASE_POSITION MOON_PHASE_TYPE_STRING STEP_COUNT STEP_GOAL STEP_PERCENT HEART_RATE
    BATTERY_PERCENT BATTERY_TEMPERATURE_CELSIUS UNREAD_NOTIFICATION_COUNT ACCELEROMETER_ANGLE_X ACCELEROMETER_ANGLE_Y
    ACCELEROMETER_ANGLE_XY""".split())
VERSION_2 = {f"WEATHER.{n}" for n in """IS_AVAILABLE CONDITION_NAME TEMPERATURE DAY_TEMPERATURE_LOW DAY_TEMPERATURE_HIGH
    CHANCE_OF_PRECIPITATION UV_INDEX""".split()}
PROVIDERS = set("""APP_SHORTCUT DATE DAY_OF_WEEK FAVORITE_CONTACT HEART_RATE NEXT_EVENT STEP_COUNT SUNRISE_SUNSET TIME_AND_DATE
    UNREAD_NOTIFICATION_COUNT WATCH_BATTERY WORLD_CLOCK DAY_AND_DATE EMPTY""".split())


def build(*items, **sections):
    quiet = {"background": {"style": "solid"}, "light": {"effect": "none"}}
    return engine.build(options.check({**quiet, **sections, "widgets": list(items)}))


class Widgets(unittest.TestCase):
    def test_every_kind_in_every_style(self):
        for name, kind in widgets.KINDS.items():
            for style in kind.styles:
                with self.subTest(f"{name} {style}"):
                    m = build({"kind": name, "style": style})
                    canvas = Image.new("RGBA", (480, 480))
                    widgets.draw(m.widgets[0], canvas)
                    left, top, right, bottom = canvas.getbbox()
                    width, height = m.widgets[0].size  # what the editor lets people grab
                    self.assertLessEqual(max(240 - left, right - 240), width / 2 + 4)
                    self.assertLessEqual(max(240 - top, bottom - 240), height / 2 + 4)
                    text = wff.xml(m)
                    names = set(re.findall(r"\[([A-Z][A-Z0-9_.]+)\]", text))
                    names = {n for n in names if not n.startswith("COMPLICATION.")}
                    self.assertLessEqual(names, VERSION_1 | (VERSION_2 if kind.version == 2 else set()))
                    root = ET.fromstring(text.encode())
                    used = {e.get("resource") for e in root.iter() if e.get("resource")}
                    self.assertEqual({u for u in used if u[0] != "["}, set(wff.resources(m)))

    def test_providers_exist(self):
        self.assertLessEqual({k.provider for k in widgets.KINDS.values() if k.provider}, PROVIDERS)

    def test_editor_groups_have_everything_once(self):
        self.assertEqual(sorted(n for names in widgets.GROUPS.values() for n in names), sorted(widgets.KINDS))

    def test_moon_is_dark_when_new_and_bright_when_full(self):
        w = widgets.defaults("moon")
        light = [np.asarray(widgets._moon(w, i).convert("L"))[20:72, 20:72].mean() for i in range(widgets.MOON_FRAMES)]
        self.assertEqual(int(np.argmax(light)), widgets.MOON_FRAMES // 2)
        self.assertLess(max(light[0], light[-1]), light[7] / 5)
        first_quarter = np.asarray(widgets._moon(w, 3).convert("L")).astype(int)
        self.assertGreater(first_quarter[46, 65], first_quarter[46, 27] + 60)  # it grows from the right

    def test_file_keeps_the_widgets(self):
        cfg = options.check({"widgets": [{"kind": "day", "style": "dial", "size": 440, "opacity": 0}, {"kind": "date", "label": "50% \"é\""}]})
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "a.toml"
            file.write_text(config.dump(cfg), "utf-8")
            self.assertEqual(config.load(file), cfg)

    def test_refuses_what_does_not_exist(self):
        for item, message in (({"kind": "hart_rate"}, "heart_rate"), ({"kind": "moon", "style": "bar"}, "moon can be drawn as moon, text"),
                              ({"style": "ring"}, "needs a kind"), ({"kind": "day", "colour": "#ffffff"}, "color"),
                              ({"kind": "weekday", "style": "dial", "names": "a,b"}, "write 7 words")):
            with self.subTest(item), self.assertRaisesRegex(UserError, message):
                options.check({"widgets": [item]})
        with self.assertRaises(UserError):
            options.check({"widgets": {"kind": "day"}})
        with self.assertRaisesRegex(UserError, "up to 8"):
            options.check({"widgets": [{"kind": "any_app"}] * 9})

    def test_label_with_percent_is_safe(self):
        for style in ("ring", "pill", "bar"):
            m = build({"kind": "battery", "style": style, "label": "5% <s>"})
            engine.snapshot(m)
            self.assertIn("5%", "".join(ET.fromstring(wff.xml(m).encode()).itertext()))

    def test_manifest_asks_only_for_what_is_used(self):
        for kind, sdk, version, sensor, editable in (("day", "33", "1", False, "false"), ("heart_rate", "33", "1", True, "false"),
                                                     ("rain", "34", "2", False, "false"), ("any_app", "33", "1", False, "true")):
            with self.subTest(kind), tempfile.TemporaryDirectory() as folder:
                wff.export(build({"kind": kind}), Path(folder))
                manifest = (Path(folder) / "AndroidManifest.xml").read_text("utf-8")
                self.assertIn(f'minSdkVersion="{sdk}"', manifest)
                self.assertIn(f'format.version" android:value="{version}"', manifest)
                self.assertEqual("READ_HEART_RATE" in manifest, sensor)
                self.assertIn(f'<Editable value="{editable}"/>', (Path(folder) / "res/xml/watch_face_info.xml").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
