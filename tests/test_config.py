import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from wristsmith import cli, config, options
from wristsmith.i18n import UserError

ROOT = Path(__file__).parent.parent


class Validation(unittest.TestCase):
    def test_empty_becomes_defaults(self):
        self.assertEqual(options.check({}), options.defaults())

    def test_defaults_follow_their_own_rules(self):
        for section, items in options.SECTIONS.items():
            for o in items:
                with self.subTest(f"{section}.{o.name}"):
                    self.assertEqual(options.check_value(section, o, o.default), o.default)

    def test_refuses_wrong_values(self):
        wrong = [
            {"art": {"size": 9999}}, {"art": {"size": "large"}}, {"art": {"size": True}},
            {"art": {"remove_background": 1}}, {"background": {"color": "red"}}, {"background": {"style": "chess"}},
            {"numerals": {"font": "arial"}}, {"numerals": {"positions": {"13": [1, 2]}}},
            {"numerals": {"positions": {"6": [1]}}}, {"general": {"id": "My-Id"}}, {"general": {"id": "../out"}},
            {"general": {"package": "alone"}}, {"general": {"name": " "}}, {"invented": {}}, {"art": 3},
        ]
        for data in wrong:
            with self.subTest(data), self.assertRaises(UserError):
                options.check(data)

    def test_suggests_the_right_name(self):
        with self.assertRaisesRegex(UserError, 'Did you mean "size"'):
            options.check({"art": {"szie": 100}})


class Files(unittest.TestCase):
    def test_writing_and_reading_gives_the_same(self):
        cfg = options.check({
            "general": {"name": 'The "é" \\ 100%', "id": "quoted"},
            "numerals": {"show": "roman", "outline_width": 2.25, "positions": {"6": [240, 373]}},
            "light": {"invert_x": True}})
        self.assertEqual(options.check(tomllib.loads(config.dump(cfg))), cfg)

    def test_variant_only_changes_what_it_asks(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "a.toml"
            file.write_text(
                '[general]\nname="A"\nid="a"\n[info]\ny=300\n[variants.b]\nname="B"\ninfo={gap=80}\n', "utf-8")
            cfg = config.load(file, "b")
        self.assertEqual((cfg["general"]["name"], cfg["general"]["id"]), ("A B", "a_b"))
        self.assertEqual((cfg["info"]["y"], cfg["info"]["gap"]), (300, 80))

    def test_examples_open_and_have_unique_ids(self):
        ids = []
        for file in ROOT.glob("examples/*/*.toml"):
            for cfg in config.load_all(file):
                ids.append(cfg["general"]["id"])
                if cfg["art"]["file"]:
                    self.assertTrue(Path(cfg["art"]["file"]).is_file(), file.name)
        self.assertGreater(len(ids), 40)
        self.assertEqual(len(ids), len(set(ids)))

    def test_documentation_is_current(self):
        written = (ROOT / "docs/options.md").read_text("utf-8").strip()
        self.assertEqual(written, options.markdown_table().strip(), "run: python docs/generate.py")


class DoubleClickTest(unittest.TestCase):
    def test_portable_program_opens_the_editor_by_itself(self):
        with mock.patch("wristsmith.editor.run") as run, mock.patch("sys.argv", ["Wristsmith.exe"]), \
                mock.patch("sys.frozen", True, create=True):
            self.assertEqual(cli.main(), 0)
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
