"""Command line."""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import __version__, apk, config, engine, options, preview, tools, watch, wff
from .i18n import UserError

NEW_FILE = """# A new watch face. The full list of options is in docs/options.md.
[general]
name = "{name}"
id = "{id}"

[art]
# file = "my_picture.png"
size = 380

[background]
style = "sunburst"

[light]
effect = "soft"

[hands]
style = "classic"

[numerals]
show = "arabic"
font = "cinzel"
"""


def _load(args) -> list[dict]:
    cfgs = []
    for file in args.files:
        cfgs += config.load_all(file, args.variant)
    ids = [wff.package(c) for c in cfgs]
    repeated = {i for i in ids if ids.count(i) > 1}
    if repeated:
        raise UserError("Watch faces with the same id: {ids}.", ids=", ".join(sorted(repeated)))
    return cfgs


def cmd_editor(args):
    from . import editor

    editor.run(Path(args.folder), args.port, not args.no_browser)


def cmd_new(args):
    file = Path(args.file).with_suffix(".toml")
    if file.exists():
        raise UserError("{path} already exists. Choose another name.", path=file)
    ident = "".join(c if c.isascii() and c.isalnum() else "_" for c in file.stem.lower()).strip("_") or "face"
    ident = ident if ident[0].isalpha() else f"f_{ident}"
    file.parent.mkdir(parents=True, exist_ok=True)
    name = file.stem.replace("_", " ").replace('"', "").capitalize()
    file.write_text(NEW_FILE.format(name=name, id=ident), "utf-8")
    print(f"Created {file}. See it with: {tools.COMMAND} preview {file}")


def cmd_preview(args):
    dials = [engine.build(c) for c in _load(args)]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(preview.page(dials), "utf-8")
    print(f"{len(dials)} watch face(s) in {out}. Open it in your browser.")


def cmd_image(args):
    folder = Path(args.output)
    folder.mkdir(parents=True, exist_ok=True)
    for cfg in _load(args):
        target = folder / f'{cfg["general"]["id"]}.png'
        engine.snapshot(engine.build(cfg)).save(target)
        print(target)


def _build_all(args) -> list[tuple[dict, Path]]:
    cfgs = _load(args)
    tools.locate()
    apk.signing_key()

    def one(cfg):
        file = apk.build(engine.build(cfg), Path(args.output))
        print(f"  {file}  {file.stat().st_size / 1e6:.1f} MB", flush=True)
        return cfg, file

    with ThreadPoolExecutor(args.jobs) as pool:
        return list(pool.map(one, cfgs))


def cmd_build(args):
    start = time.time()
    built = _build_all(args)
    print(f"{len(built)} APK(s) in {time.time() - start:.0f} s")


def cmd_install(args):
    serial = watch.choose(args.serial)
    built = _build_all(args)
    for cfg, file in built:
        watch.install(file, serial)
        print(f'  installed: {cfg["general"]["name"]}')
    watch.activate(wff.package(built[-1][0]), serial)
    print(f'On your wrist: {built[-1][0]["general"]["name"]}')


def cmd_pair(args):
    code = args.code or input("6-digit code shown on the watch: ").strip()
    watch.pair(args.address, code)
    print(f"Paired. Now: {tools.COMMAND} connect IP:PORT (the port on the main screen, which is different)")


def cmd_connect(args):
    watch.connect(args.address)
    print("Connected.")


def cmd_setup(args):
    print(f"This downloads about 130 MB of official Android tools.\nLicense: {tools.LICENSE}")
    if not args.yes and input("Have you read and do you accept it? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Nothing was downloaded.")
        return
    tools.setup()


def cmd_options(_args):
    print(options.markdown_table())


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wristsmith", description="Watch face maker for Wear OS.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    c = sub.add_parser("editor", help="open the visual editor in your browser")
    c.add_argument("folder", nargs="?", default="my_faces", help="where to save (default: my_faces)")
    c.add_argument("--port", type=int, default=8123)
    c.add_argument("--no-browser", action="store_true", help="only print the address")
    c.set_defaults(run=cmd_editor)

    c = sub.add_parser("new", help="create a .toml file to start from")
    c.add_argument("file")
    c.set_defaults(run=cmd_new)

    def with_files(name, help, run, output):
        c = sub.add_parser(name, help=help)
        c.add_argument("files", nargs="+", help="one or more .toml files")
        c.add_argument("-v", "--variant", action="append", help="only this variant (can be repeated)")
        c.add_argument("-o", "--output", default=output, help=f"default: {output}")
        c.set_defaults(run=run)
        return c

    with_files("preview", "make a page to view in the browser", cmd_preview, "output/preview.html")
    with_files("image", "save pictures as PNG", cmd_image, "output")
    for name, help, run in (("build", "build the APKs", cmd_build),
                            ("install", "build and install on the connected watch", cmd_install)):
        c = with_files(name, help, run, "output")
        c.add_argument("-j", "--jobs", type=int, default=4, choices=range(1, 17), metavar="N", help="how many at once (default: 4)")
        if name == "install":
            c.add_argument("--serial", help="which watch, if there is more than one")

    c = sub.add_parser("setup", help="download the Android tools")
    c.add_argument("--yes", action="store_true", help="accept the license without asking")
    c.set_defaults(run=cmd_setup)

    c = sub.add_parser("pair", help="pair with the watch over Wi-Fi")
    c.add_argument("address", help="IP:PORT from the pairing screen")
    c.add_argument("code", nargs="?")
    c.set_defaults(run=cmd_pair)

    c = sub.add_parser("connect", help="connect to a watch that is already paired")
    c.add_argument("address", help="IP:PORT from the main debugging screen")
    c.set_defaults(run=cmd_connect)

    c = sub.add_parser("options", help="list every option, as Markdown")
    c.set_defaults(run=cmd_options)
    return p


def main(arguments: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # the Windows terminal is not always UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if arguments is None:
        arguments = sys.argv[1:]
    if not arguments and getattr(sys, "frozen", False):  # double click on the .exe
        arguments = ["editor"]
    args = parser().parse_args(arguments)
    try:
        args.run(args)
    except UserError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted.", file=sys.stderr)
        return 130
    return 0
