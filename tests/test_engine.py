import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from wristsmith import art, backgrounds, engine, hands, lettering, options, preview, wff


def build(**sections):
    return engine.build(options.check(sections))


class Parts(unittest.TestCase):
    def test_every_hand_has_a_drawing(self):
        self.assertEqual(set(hands.STYLES), set(options.HANDS))
        for name in options.HANDS:
            with self.subTest(name):
                for hand in hands.prepare({**options.defaults()["hands"], "style": name}).values():
                    # the pivot must fall inside the image, or the hand turns crooked
                    self.assertTrue(0 < hand.pivot < hand.image.height)
                    self.assertEqual(hand.image.width % 2, 0)

    def test_every_background_has_a_drawing(self):
        self.assertEqual(set(backgrounds.STYLES) | {"image"}, set(options.BACKGROUNDS))
        for name in backgrounds.STYLES:
            with self.subTest(name):
                image = backgrounds.prepare({**options.defaults()["background"], "style": name})
                self.assertEqual(image.size, (480, 480))

    def test_every_font_writes_everything(self):
        op = {**options.defaults()["numerals"], "size": 30, "finish": "plain"}
        for font in options.FONTS:
            for text in ("0123456789", "XVIII"):
                with self.subTest(f"{font} {text}"):
                    self.assertGreater(lettering.write(text, {**op, "font": font}).width, 30)

    def test_every_finish_paints_without_a_frame(self):
        op = {**options.defaults()["numerals"], "font": "anton"}
        looks = set()
        for finish in options.FINISHES:
            with self.subTest(finish):
                image = lettering.write("7", {**op, "finish": finish})
                looks.add(image.tobytes())
                alpha = np.asarray(image.getchannel("A"))
                self.assertGreater(alpha.max(), 250)
                self.assertLess(max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max()), 60)
        self.assertEqual(len(looks), len(options.FINISHES))

    def test_digits_are_equally_wide(self):
        digits = lettering.digits(options.defaults()["time"])
        self.assertEqual(len({i.size for c, i in digits.items() if c != ":"}), 1)
        self.assertEqual(len({i.height for i in digits.values()}), 1)

    def test_removing_the_background_keeps_the_inside(self):
        image = Image.new("RGBA", (200, 200), (240, 240, 240, 255))
        d = ImageDraw.Draw(image)
        d.ellipse((40, 40, 160, 160), fill=(200, 30, 30, 255))
        d.ellipse((85, 85, 115, 115), fill=(240, 240, 240, 255))  # backdrop color, but enclosed
        alpha = art.remove_background(image, 12).getchannel("A")
        self.assertEqual([alpha.getpixel(p) for p in ((5, 5), (60, 100), (100, 100))], [0, 255, 255])


class Dials(unittest.TestCase):
    def test_time_type_decides_what_is_drawn(self):
        for kind, digital, analog in (("hands", False, True), ("digital", True, False), ("both", True, True)):
            with self.subTest(kind):
                m = build(time={"type": kind})
                self.assertEqual((bool(m.digits), bool(m.hands)), (digital, analog))

    def test_soft_light_brightens_only_where_it_falls(self):
        m = build(background={"style": "solid", "color": "#808080", "ticks": "none"}, light={"on_background": "together"},
                  time={"type": "digital"}, info={"date": False, "battery": False})
        right = np.asarray(engine.snapshot(m, tilt=(40, 0)).convert("L")).astype(int)
        left = np.asarray(engine.snapshot(m, tilt=(-40, 0)).convert("L")).astype(int)
        self.assertGreater(right[300, 430], right[300, 50] + 20)
        self.assertGreater(left[300, 50], left[300, 430] + 20)

    def test_light_on_the_background(self):
        self.assertIsNotNone(build(numerals={"show": "arabic"}).lit_background)
        self.assertIsNone(build(light={"on_background": "still"}).lit_background)

    def test_holo_has_no_seam(self):
        self.assertAlmostEqual(engine.holo_pose(179.9), engine.holo_pose(-179.9), places=1)

    def test_xml_only_uses_resources_that_exist(self):
        cases = [
            {}, {"light": {"effect": "holo"}}, {"light": {"effect": "none"}, "time": {"type": "both"}},
            {"time": {"type": "digital"}, "info": {"steps": True, "opacity": 0.0}},
            {"hands": {"seconds": "none"}, "info": {"date": False, "battery": False}}]
        for case in cases:
            with self.subTest(case):
                m = build(**case)
                root = ET.fromstring(wff.xml(m).encode())
                used = {e.get("resource") for e in root.iter() if e.get("resource")}
                self.assertEqual(used, set(wff.resources(m)))

    def test_steps_text_is_escaped(self):
        root = ET.fromstring(wff.xml(build(info={"steps": True, "steps_text": "<50% & up"})).encode())
        self.assertIn("%s <50%% & up", {(e.text or "").strip() for e in root.iter("Template")})

    def test_export_escapes_the_name(self):
        m = build(general={"name": "D'Artagnan & \"Co\" <1>"})
        with tempfile.TemporaryDirectory() as folder:
            wff.export(m, Path(folder))
            root = ET.parse(Path(folder) / "res/values/strings.xml").getroot()
            manifest = ET.parse(Path(folder) / "AndroidManifest.xml").getroot()
        self.assertEqual([e.tag for e in manifest.find("application")], ["meta-data", "property"])
        self.assertEqual(root[0].text, "D\\'Artagnan & \\\"Co\\\" <1>")

    def test_preview_is_a_single_page(self):
        html = preview.page([build(general={"name": "</script>"})])
        self.assertNotIn("/*DATA*/", html)
        self.assertEqual(html.count("</script>"), 1)
        self.assertNotIn("http", html.split("data:image")[0])


if __name__ == "__main__":
    unittest.main()
