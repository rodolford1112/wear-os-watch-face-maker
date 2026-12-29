import ast
import re
import string
import unittest
from pathlib import Path

from wristsmith import config, effects, layers, options, widgets
from wristsmith.i18n import LANGUAGES, UserError, catalog, translate

ROOT = Path(__file__).parent.parent
CODE = ROOT / "wristsmith"


def pretty(name):
    return (name[0].upper() + name[1:]).replace("_", " ")


def option_texts():
    for items in options.SECTIONS.values():
        for o in items:
            yield pretty(o.name)
            if o.type != "positions":  # the editor explains this one in its own words
                yield o.help
            # font files keep their own names; "12" and "24" are the same everywhere
            for c in options.DRAWN_FONTS if o.type == "font" else o.choices:
                if not c.isdigit():
                    yield pretty(c)


def list_texts():
    for o in (*widgets.OPTIONS, *layers.OPTIONS, *effects.OPTIONS):
        yield from (pretty(o.name), o.help, *map(pretty, o.choices))
    yield from map(pretty, effects.SETS)
    yield from effects.GROUPS
    yield from map(pretty, (*widgets.KINDS, *widgets.STYLES, *widgets.SETS))
    yield from widgets.GROUPS


def page_texts():
    yield from re.findall(r'data-(?:t|hint|label)="([^"]+)"', (CODE / "web/editor.html").read_text("utf-8"))
    script = (CODE / "web/editor.js").read_text("utf-8")
    yield from re.findall(r"\bt\('([^']+)'", (CODE / "web/drag.js").read_text("utf-8"))
    yield from re.findall(r"\bpress\('([^']+)'", script)
    yield from re.findall(r"\b(?:t|busy)\('([^']+)'", script)
    yield from re.findall(r"\w+: '([A-Z][^']*)'", script.split("};")[0])
    yield from re.findall(r"\['(?:mine|examples)', '([^']+)'\]", script)
    yield re.search(r"'(Moves single numerals\. Write[^']+)'", script)[1]


def code_messages():
    for file in CODE.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                if name in ("UserError", "_t"):
                    yield node.args[0].value


def variant_names():
    for file in ROOT.glob("examples/*/*.toml"):
        yield from map(pretty, config.variants(file))


def fields(text):
    return sorted(f for _, f, _, _ in string.Formatter().parse(text) if f)


class Translations(unittest.TestCase):
    def test_every_text_has_a_translation_and_none_is_left_over(self):
        used = {*option_texts(), *list_texts(), *page_texts(), *code_messages(), *variant_names()}
        self.assertGreater(len(used), 250)
        for language in LANGUAGES:
            if language != "en":
                with self.subTest(language):
                    self.assertEqual(used - set(catalog(language)), set(), "missing")
                    self.assertEqual(set(catalog(language)) - used, set(), "unused")

    def test_translations_keep_the_placeholders(self):
        for language in LANGUAGES:
            for source, text in catalog(language).items():
                with self.subTest(language=language, text=source):
                    self.assertTrue(text.strip())
                    if source not in {*option_texts(), *list_texts()}:  # help texts are never formatted
                        self.assertEqual(fields(text), fields(source))

    def test_nested_errors_are_translated_whole(self):
        try:
            options.check({"art": {"szie": 1}})
        except UserError as error:
            whole = UserError("{file}: {detail}", file="a.toml", detail=error)
        self.assertEqual(whole.translated("pt-BR"), "a.toml: [art] não tem a opção 'szie'. Você quis dizer \"size\"?")
        self.assertIn("Did you mean", str(whole))

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(translate("Watch connected.", "../../etc"), "Watch connected.")


if __name__ == "__main__":
    unittest.main()
