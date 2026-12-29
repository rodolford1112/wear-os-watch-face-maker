import math
import re
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from wristsmith import config, effects, engine, layers, motion, options, preview, wff
from wristsmith.i18n import UserError

ROOT = Path(__file__).parent.parent
ART = str(ROOT / "examples/effects/art/gear_brass.webp")
QUIET = {"background": {"style": "solid", "color": "#405060", "ticks": "none"}, "light": {"effect": "none"},
         "info": {"date": False, "battery": False}}
SOURCES = {"ACCELEROMETER_ANGLE_X", "ACCELEROMETER_ANGLE_Y", "SECOND_MILLISECOND"}


def build(**sections):
    return engine.build(options.check({**QUIET, **sections}))


class Effects(unittest.TestCase):
    def test_every_effect_draws_and_changes(self):
        still = np.asarray(engine.snapshot(build())).astype(int)
        for name, kind in effects.KINDS.items():
            with self.subTest(name):
                m = build(effects=[{"kind": name, "on": "everything"}])
                # the flash of the storm and the passing shine are short, so several moments are needed
                frames = [np.asarray(engine.snapshot(m, clock=(10, 8, t), tilt=tilt)).astype(int)[:, :, :3]
                          for t, tilt in ((32, (0, 0)), (32, (30, 20)), (1, (0, 0)), (5.8, (0, 0)), (7.9, (0, 0)))]
                self.assertTrue(any(np.abs(f - still[:, :, :3]).max() > 25 for f in frames), "it cannot be seen")
                formulas = [f for s in m.effects[0].sprites for f in s["move"].values()]
                if "speed" in kind.uses:
                    self.assertTrue(any(map(motion.follows_clock, formulas)))
                elif name != "vignette":
                    self.assertTrue(any(re.search(r"\bt[xy]\b", f) for f in formulas))

    def test_movements_do_not_jump_when_the_minute_ends(self):
        for name, kind in effects.KINDS.items():
            for speed in (.25, 1, 1.37, 4):
                e = effects.prepare({**effects.defaults(name), "speed": speed}, 0)
                for s in e.sprites:
                    for target, formula in s["move"].items():
                        with self.subTest(f"{name} {target} x{speed}"):
                            end, start = (motion.value(formula, (0, 0), t) for t in (59.99999, 0))
                            if abs(end - start) > .1:  # only a whole turn or a whole tile may restart
                                self.assertRegex(formula, "fract")
                                size = {"angle": 360, "x": s["width"], "y": s["height"], "alpha": 1}[target]
                                self.assertTrue(abs(abs(end - start) - size) < 1 or name in ("shine", "scanlines"), f"{end} {start}")

    def test_watch_and_python_agree(self):
        light = options.defaults()["light"]
        formula = "10 + 20 * tx - 5 * ty + 3 * fract(4 * t / 60) + clamp(t, 0, 2)"
        text = motion.for_watch(formula, light)
        self.assertEqual(set(re.findall(r"\[(\w+)\]", text)), SOURCES)
        for x, y, t in ((0, 25, 3), (20, 5, 47), (80, -70, 11.5)):
            plain = text.replace("[ACCELEROMETER_ANGLE_X]", str(x)).replace("[ACCELEROMETER_ANGLE_Y]", str(y)).replace("[SECOND_MILLISECOND]", str(t))
            tilt = tuple(max(-1, min(1, v / light["max_tilt"])) for v in (x, y - light["rest_tilt"]))
            self.assertAlmostEqual(eval(plain, motion.TOOLS), motion.value(formula, tilt, t), places=2)

    def test_what_follows_the_clock_is_not_eased(self):
        root = ET.fromstring(wff.xml(build(effects=[{"kind": "snow"}, {"kind": "glare"}])).encode())
        for e in root.iter("Transform"):
            self.assertEqual("SECOND_MILLISECOND" in e.get("value"), e.find("Animation") is None)

    def test_an_effect_stays_where_it_was_asked(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        Image.new("RGB", (100, 100), "#806040").save(Path(folder.name) / "square.png")
        art = {"file": str(Path(folder.name) / "square.png"), "size": 200, "shadow": 0.0}
        plain = np.asarray(engine.snapshot(build(art=art, time={"type": "digital"}))).astype(int)
        for where, inside, outside in (("artwork", True, False), ("background", False, True)):
            m = build(art=art, time={"type": "digital"}, effects=[{"kind": "vignette", "on": where, "color": "#ff0000", "size": 2, "opacity": 1}])
            change = np.abs(np.asarray(engine.snapshot(m)).astype(int) - plain).max(-1)
            self.assertEqual((bool(change[170, 150] > 8), bool(change[240, 30] > 8)), (inside, outside))

    def test_refuses_what_does_not_exist(self):
        for items, message in (([{"kind": "glair"}], "glare"), ([{}], "needs a kind"), ([{"kind": "snow", "sped": 1}], "speed"),
                               ([{"kind": "snow"}] * 6, "limit is 5"), ("snow", r"\[\[effects\]\]")):
            with self.subTest(items), self.assertRaisesRegex(UserError, message):
                options.check({"effects": items})

    def test_sets_and_groups(self):
        self.assertEqual(sorted(n for names in effects.GROUPS.values() for n in names), sorted(effects.KINDS))
        for name, items in effects.SETS.items():
            with self.subTest(name):
                build(effects=items)


class Layers(unittest.TestCase):
    def test_every_movement_in_every_place(self):
        for place in layers.PLACES:
            for move in layers.MOTIONS:
                with self.subTest(f"{place} {move}"):
                    m = build(layers=[{"file": ART, "place": place, "motion": move}], light={"effect": "soft"})
                    engine.snapshot(m)
                    self.assertEqual(len(m.layers), int(place in ("float", "top")))
                    self.assertAlmostEqual(m.boxes["layers.0"][0], 240, delta=2)

    def test_depth_separates_two_layers(self):
        def left_edge(tilt, depth):
            m = build(layers=[{"file": ART, "size": 200, "depth": depth, "shadow": 0.0}], time={"type": "digital"})
            row = np.asarray(engine.snapshot(m, tilt=(tilt, 0)))[240].astype(int)
            return int(np.argmax(np.abs(row[10:] - row[20]).max(-1) > 20))
        self.assertEqual(left_edge(40, 30) - left_edge(-40, 30), 60)
        self.assertEqual(left_edge(40, -30) - left_edge(-40, -30), -60)

    def test_numerals_stay_above_floating_pictures(self):
        m = build(layers=[{"file": ART, "size": 480}], numerals={"show": "arabic"})
        self.assertIsNotNone(m.numerals)
        self.assertIsNone(build(numerals={"show": "arabic"}).numerals)

    def test_files_travel_with_the_dial(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            Image.new("RGB", (30, 20), "red").save(folder / "a.png")
            (folder / "a.toml").write_text('[[layers]]\nfile = "a.png"\ndepth = -9\n[[effects]]\nkind = "rain"\nspeed = 2.0\n', "utf-8")
            cfg = config.load(folder / "a.toml")
            self.assertEqual(Path(cfg["layers"][0]["file"]), (folder / "a.png").resolve())
            self.assertEqual(options.check(tomllib.loads(config.dump(cfg))), cfg)

    def test_a_layer_without_picture_is_ignored(self):
        for place in layers.PLACES:
            engine.snapshot(build(layers=[{"place": place}]))


class Watch(unittest.TestCase):
    CASES = {
        "art": {"art": {"file": ART}, "effects": [{"kind": "glitter"}, {"kind": "storm"}, {"kind": "window", "place": "over"}], "light": {"effect": "soft"}},
        "layers": {"layers": [{"file": ART, "depth": -20}, {"file": ART, "motion": "spin"}, {"file": ART, "place": "top", "motion": "pulse"},
                              {"file": ART, "place": "background"}], "effects": [{"kind": "oil", "on": "artwork"}], "numerals": {"show": "roman"}},
        "lit": {"layers": [{"file": ART}], "light": {"effect": "soft"}, "time": {"type": "both"}},
    }

    def test_xml_only_uses_resources_that_exist(self):
        for name, case in self.CASES.items():
            with self.subTest(name):
                m = build(**case)
                root = ET.fromstring(wff.xml(m).encode())
                self.assertEqual({e.get("resource") for e in root.iter() if e.get("resource")}, set(wff.resources(m)))

    def test_effects_rest_on_the_always_on_screen(self):
        root = ET.fromstring(wff.xml(build(**self.CASES["art"])).encode())
        groups = [g for g in root.iter("Group") if (g.get("name") or "").startswith("effect_")]
        self.assertEqual(len(groups), 3)
        for g in groups:
            self.assertEqual((g.find("Variant").get("mode"), g.find("Variant").get("value")), ("AMBIENT", "0"))

    def test_browser_gets_everything_it_needs(self):
        for name, case in self.CASES.items():
            with self.subTest(name):
                data = preview.data(build(**case))
                sprites = [s for place in data["effects"].values() for e in place for s in (*e["sprites"], *([e["mask"]] if e["mask"] else []))]
                sprites += [s for place in data["layers"].values() for i in place for s in (i["sprite"], *([i["lit"]] if i["lit"] else []))]
                self.assertTrue(sprites)
                self.assertLessEqual({s["resource"] for s in sprites}, set(data["images"]))
                for s in sprites:
                    for formula in s["move"].values():
                        self.assertLessEqual(set(re.findall(r"[a-z]+", formula)), {"tx", "ty", "t", "sin", "cos", "abs", "floor", "fract", "clamp"})
                        self.assertTrue(math.isfinite(motion.value(formula, (.3, -.4), 12.3)))


if __name__ == "__main__":
    unittest.main()
