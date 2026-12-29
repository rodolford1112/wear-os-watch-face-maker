"""Rebuilds docs/options.md and the README pictures. Run from the root: python docs/generate.py"""

import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from wristsmith import backgrounds, config, engine, hands, lettering, options  # noqa: E402

IMAGES = ROOT / "docs" / "images"
PAPER = (24, 25, 28)
TINTS = {name: {"color": color, "color2": color2} for name, color, color2 in (
    ("solid", "#3d5a80", "#000000"), ("brushed", "#c9d2dc", "#1b1f26"), ("clous", "#8fa9c4", "#0d1218"), ("geneva", "#cfd4da", "#22262c"),
    ("waves", "#6fb0d8", "#0a1a2c"), ("marble", "#e8e2d4", "#14181c"), ("nebula", "#7a4bd8", "#d0407a"), ("topographic", "#8fd0a0", "#0f1c18"),
    ("mosaic", "#48b0c8", "#5a2068"), ("sunset", "#ff4fa0", "#1a0a38"), ("wood", "#c98a50", "#24130a"))}


def label(d, x, y, text, size=20):
    font = ImageFont.truetype(str(lettering.FONTS / "rajdhani.ttf"), size)
    d.text((x, y), text, font=font, fill=(214, 209, 198), anchor="mm")


def photo(cfg, side):
    return engine.snapshot(engine.build(cfg)).resize((side, side), Image.LANCZOS)


def grid(items, columns, side, file, named=True):
    row = side + (44 if named else 16)
    sheet = Image.new("RGB", (columns * (side + 18) + 18, -(-len(items) // columns) * row + 18), PAPER)
    d = ImageDraw.Draw(sheet)
    for i, (name, image) in enumerate(items):
        x, y = 18 + i % columns * (side + 18), 18 + i // columns * row
        sheet.paste(image, (x, y), image)
        if named:
            label(d, x + side / 2, y + side + 15, name)
    sheet.save(IMAGES / file, quality=88, method=6)


def example(path, variant=None):
    return config.load(ROOT / "examples" / path, variant)


def cover():
    chosen = [
        ("fallen/cologne2026_gold.toml", "roman"), ("original/pocket.toml", None), ("fallen/cologne2026_holo.toml", "numbers"),
        ("original/diver.toml", None), ("fallen/katowice2019_gold.toml", "numbers"), ("fallen/rio2022_gold.toml", "digital"),
        ("original/pilot.toml", None), ("original/arcade.toml", None)]
    grid([("", photo(example(*e), 260)) for e in chosen], 4, 260, "cover.webp", named=False)


def fallen():
    items = []
    for file in sorted((ROOT / "examples/fallen").glob("*.toml")):
        for variant in ("digital", "numbers") if config.variants(file) else ():
            cfg = config.load(file, variant)
            items.append((cfg["general"]["name"].replace("FalleN ", ""), photo(cfg, 200)))
    grid(items, 5, 200, "fallen.webp")


def hand_sheet():
    """Hour and minute hands of every style, upright, then a row of second hands."""
    base = options.defaults()["hands"]
    sheet = Image.new("RGB", (8 * 140 + 18, 4 * 270 + 330), PAPER)
    d = ImageDraw.Draw(sheet)

    def put(hand, x, bottom):
        sheet.paste(hand.image, (round(x - hand.image.width / 2), bottom - hand.pivot), hand.image)

    for i, name in enumerate(options.HANDS):
        x, bottom = 79 + i % 8 * 140, 216 + i // 8 * 270
        parts = hands.prepare({**base, "style": name})
        put(parts["hour"], x - 26, bottom)
        put(parts["minute"], x + 26, bottom)
        label(d, x, bottom + 42, name)
    for i, name in enumerate(options.SECONDS[1:]):
        x = 73 + i * 124
        put(hands.prepare({**base, "seconds": name})["second"], x, 1318)
        label(d, x, 1390, name)
    sheet.save(IMAGES / "hands.webp", quality=88, method=6)


def background_sheet():
    disc = Image.new("L", (680, 680))
    ImageDraw.Draw(disc).ellipse((0, 0, 679, 679), fill=255)
    items = []
    for name in backgrounds.STYLES:
        op = {**options.defaults()["background"], "style": name, "ticks": "none", **TINTS.get(name, {"color": "#ffdb99"})}
        image = backgrounds.prepare(op).resize((170, 170), Image.LANCZOS)
        image.putalpha(disc.resize((170, 170), Image.LANCZOS))
        items.append((name, image))
    grid(items, 5, 170, "backgrounds.webp")


def text_sheet(names, key, text, file, extra):
    base = options.defaults()["numerals"]
    sheet = Image.new("RGB", (4 * 208 + 18, -(-len(names) // 4) * 112 + 18), PAPER)
    d = ImageDraw.Draw(sheet)
    for i, name in enumerate(names):
        x, y = 18 + i % 4 * 208, 18 + i // 4 * 112
        image = lettering.write(text, {**base, **extra, key: name})
        image.thumbnail((190, 60))
        sheet.paste(image, (x + (190 - image.width) // 2, y + (64 - image.height) // 2), image)
        label(d, x + 95, y + 80, name)
    sheet.save(IMAGES / file, quality=90, method=6)


def _frame(task):
    cfgs, t = task
    turn = 2 * math.pi * t
    sheet = Image.new("RGB", (3 * 250 + 40, 270), PAPER)
    for i, cfg in enumerate(cfgs):
        image = engine.snapshot(engine.build(cfg), tilt=(38 * math.sin(turn), 30 * math.cos(turn)), angle=60 * math.sin(turn))
        image = image.resize((250, 250), Image.LANCZOS)
        sheet.paste(image, (10 + i * 260, 10), image)
    return sheet


def effect_sheet():
    files = ("effects/alpine", "effects/gears", "effects/synthwave", "effects/reef", "effects/thunder", "fallen/fallen_card")
    cfgs = [example(f"{f}.toml") for f in files]
    grid([(cfg["general"]["name"], photo(cfg, 300)) for cfg in cfgs], 3, 300, "effects.webp")


def _depth_frame(task):
    cfgs, i, count = task
    turn = 2 * math.pi * i / count
    sheet = Image.new("RGB", (3 * 250 + 40, 270), PAPER)
    for n, cfg in enumerate(cfgs):
        image = engine.snapshot(engine.build(cfg), clock=(10, 8, 30 + i * .1), tilt=(40 * math.sin(turn), 26 * math.sin(2 * turn)))
        sheet.paste(image := image.resize((250, 250), Image.LANCZOS), (10 + n * 260, 10), image)
    return sheet


def depth():
    cfgs = [example("effects/alpine.toml"), example("fallen/fallen_card.toml"), example("effects/gears.toml")]
    with ProcessPoolExecutor(6) as pool:
        frames = list(pool.map(_depth_frame, [(cfgs, i, 40) for i in range(40)]))
    frames[0].save(IMAGES / "layers.webp", save_all=True, append_images=frames[1:], duration=100, loop=0, quality=62, method=4)


def animation():
    cfgs = [example("fallen/cologne2016_gold.toml", "analog"), example("fallen/cologne2026_holo.toml", "analog"),
            example("original/pilot.toml")]
    with ProcessPoolExecutor(6) as pool:
        frames = list(pool.map(_frame, [(cfgs, i / 30) for i in range(30)]))
    frames[0].save(IMAGES / "light.webp", save_all=True, append_images=frames[1:], duration=90, loop=0, quality=70, method=4)


if __name__ == "__main__":
    IMAGES.mkdir(exist_ok=True)
    (ROOT / "docs/options.md").write_text(options.markdown_table(), "utf-8", newline="\n")
    cover()
    fallen()
    hand_sheet()
    background_sheet()
    text_sheet(options.FONTS, "font", "1239", "fonts.webp", {"size": 44})
    text_sheet(options.FINISHES, "finish", "12369", "finishes.webp", {"font": "anton", "size": 50, "color": "#f0b83c", "color2": "#8a3ffc"})
    effect_sheet()
    depth()
    animation()
