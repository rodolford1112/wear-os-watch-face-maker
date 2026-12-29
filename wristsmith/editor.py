"""Visual editor: a small server that only answers this computer."""

from __future__ import annotations

import functools
import io
import json
import os
import re
import shutil
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from . import apk, backgrounds, config, effects, engine, hands, layers, lettering, options, preview, watch, wff, widgets
from .i18n import LANGUAGES, UserError, catalog, translate

EXAMPLES = Path(__file__).parent.parent / "examples"
LIMIT = 40 * 1024 * 1024
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".ttf": "font/ttf"}
# One drawing at a time: two at once would only slow both down.
_drawing = threading.Lock()


@functools.lru_cache(maxsize=256)
def sample(kind: str, name: str) -> bytes:
    """Thumbnail for the choice buttons."""
    op = {s: dict(v) for s, v in options.defaults().items()}
    if kind == "hands" and name in options.HANDS:
        parts = hands.prepare({**op["hands"], "style": name, "seconds": "none"})
        image = Image.new("RGBA", (120, 240))
        for part, x in ((parts["hour"], 34), (parts["minute"], 84)):
            image.paste(part.image, (x - part.image.width // 2, 212 - part.pivot), part.image)
    elif kind == "background" and name in backgrounds.STYLES:
        tint = {"color": "#ffdb99"} if name != "solid" else {"color": "#3a3f52"}
        image = backgrounds.prepare({**op["background"], **tint, "style": name, "ticks": "none"}).resize((120, 120), Image.LANCZOS)
    elif kind == "font" and name in options.FONTS:
        image = lettering.write("1239", {**op["numerals"], "font": name, "finish": "plain", "color": "#ece8df", "outline_width": 0.0, "size": 34})
    elif kind == "finish" and name in options.FINISHES:
        colors = {"stars": ("#5fc8ff", "#ff5fd0")}.get(name, ("#f0cd78", "#5a4020"))
        image = lettering.write("12", {**op["numerals"], "font": "anton", "finish": name, "color": colors[0], "color2": colors[1], "size": 40})
    elif kind == "widget" and name in widgets.KINDS:
        w = widgets.prepare({**widgets.defaults(name), "x": 240, "y": 240}, 0)
        whole = Image.new("RGBA", (480, 480))
        widgets.draw(w, whole)
        width, height = w.size
        image = whole.crop((240 - width // 2 - 2, 240 - height // 2 - 2, 240 + width // 2 + 2, 240 + height // 2 + 2))
    elif kind == "effect" and name in effects.KINDS:
        image = engine.effect_sample(name)
    else:
        raise UserError("Unknown sample.")
    memory = io.BytesIO()
    image.save(memory, "PNG")
    return memory.getvalue()


def schema() -> dict:
    sections = {**options.SECTIONS, "layers": layers.OPTIONS, "effects": effects.OPTIONS}
    return {section: [{"name": o.name, "type": o.type, "default": o.default, "help": o.help, "low": o.low,
                       "high": o.high, "choices": o.choices or (options.FONTS if o.type == "font" else ())}
                      for o in items] for section, items in sections.items()}


class Workshop:
    """What the editor can do with a working folder."""

    def __init__(self, folder: Path):
        self.folder = folder.resolve()

    def faces(self) -> list[dict]:
        found = []
        for group, root in (("mine", self.folder), ("examples", EXAMPLES)):
            for file in sorted(root.rglob("*.toml")) if root.is_dir() else []:
                if group == "mine" and EXAMPLES.resolve() in file.resolve().parents:
                    continue
                try:
                    general = config.read(file).get("general")
                except UserError:
                    continue
                if not isinstance(general, dict):  # pyproject.toml and other TOML files that are not watch faces
                    continue
                name, variants = general.get("name", file.stem), config.variants(file)
                found.append({"group": group, "file": str(file), "name": name, "variants": variants})
        return found

    def open(self, file: str, variant: str | None) -> dict:
        if file not in {m["file"] for m in self.faces()}:
            raise UserError("This file is not in the working folder.")
        return config.load(file, variant or None)

    def receive_art(self, name: str, data: bytes) -> str:
        clean = re.sub(r"[^\w.-]+", "_", Path(name).name).lstrip(".") or "art.png"
        if Path(clean).suffix.lower() not in (".png", ".webp", ".jpg", ".jpeg"):
            raise UserError("Use a PNG, WebP or JPG picture.")
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception:
            raise UserError("This file does not look like a picture.") from None
        target = self.folder / "art" / clean
        target.parent.mkdir(parents=True, exist_ok=True)
        number = 2
        while target.exists() and target.read_bytes() != data:
            target = target.with_name(f"{Path(clean).stem}_{number}{Path(clean).suffix}")
            number += 1
        target.write_bytes(data)
        return str(target)

    def save(self, cfg: dict) -> Path:
        """Write the TOML and bring outside pictures along, so the folder can be shared."""
        for group, option in config.files(cfg):
            path = Path(group[option])
            if not path.is_absolute() or not path.is_file():
                continue
            if self.folder not in path.resolve().parents:
                copy = self.folder / "art" / path.name
                copy.parent.mkdir(parents=True, exist_ok=True)
                if copy.exists() and copy.read_bytes() != path.read_bytes():
                    copy = copy.with_name(f'{cfg["general"]["id"]}_{path.name}')
                shutil.copyfile(path, copy)
                path = copy
            group[option] = path.resolve().relative_to(self.folder).as_posix()
        self.folder.mkdir(parents=True, exist_ok=True)
        file = self.folder / f'{cfg["general"]["id"]}.toml'
        if file.exists():  # the previous version is kept
            os.replace(file, file.with_suffix(".toml.bak"))
        file.write_text(config.dump(cfg), "utf-8")
        return file

    def build(self, cfg: dict) -> Path:
        with _drawing:
            dial = engine.build(cfg)
        return apk.build(dial, self.folder / "output")


def _make_handler(workshop: Workshop):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Wristsmith"

        def log_message(self, *_):
            pass

        def _is_local(self) -> bool:
            """Refuse outside pages that try to reach the editor through the browser."""
            port = self.server.server_address[1]
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def _reply(self, body: bytes, kind: str, status=HTTPStatus.OK, cache=False):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, status=HTTPStatus.OK):
            self._reply(json.dumps(data, ensure_ascii=False).encode(), "application/json", status)

        def _attempt(self, action):
            try:
                action()
            except UserError as error:
                self._json({"error": error.translated(self._language())}, HTTPStatus.UNPROCESSABLE_ENTITY)
            except (BrokenPipeError, ConnectionError):
                pass  # the browser gave up on this request and already made another
            except Exception as error:
                traceback.print_exc()
                self._json({"error": self._t("Unexpected error: {detail}. See the terminal for details.", detail=error)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_GET(self):
            if not self._is_local():
                return self.send_error(HTTPStatus.FORBIDDEN)
            self._attempt(self._get)

        def do_POST(self):
            # The custom header makes browsers ask for permission, which other sites never get.
            if not self._is_local() or self.headers.get("X-Wristsmith") != "1":
                return self.send_error(HTTPStatus.FORBIDDEN)
            self._attempt(self._post)

        def _language(self) -> str:
            return self.headers.get("X-Language", "en")

        def _t(self, message: str, **values) -> str:
            return translate(message, self._language(), **values)

        def _get(self):
            url = urlsplit(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            parts = url.path.strip("/").split("/")
            if parts == [""]:
                return self._reply((preview.WEB / "editor.html").read_bytes(), TYPES[".html"])
            if parts == ["api", "start"]:
                return self._json({"schema": schema(), "widgets": widgets.schema(), "effects": effects.schema(),
                                   "layers": {"defaults": layers.defaults(), "limit": layers.MAX_LAYERS}, "faces": workshop.faces(), "defaults": options.defaults(), "languages": LANGUAGES})
            if parts == ["api", "open"]:
                return self._json(workshop.open(query.get("file", ""), query.get("variant")))
            if parts == ["api", "locale"]:
                return self._json(catalog(query.get("language", "en")))
            if parts[0] == "sample" and len(parts) == 3:
                return self._reply(sample(parts[1], parts[2]), "image/png", cache=True)
            if parts[0] in ("web", "fonts") and len(parts) == 2:
                root = preview.WEB if parts[0] == "web" else lettering.FONTS
                allowed = {p.name: p for p in root.iterdir() if p.suffix in TYPES}
                if parts[1] in allowed:
                    file = allowed[parts[1]]
                    return self._reply(file.read_bytes(), TYPES[file.suffix], cache=parts[0] == "fonts")
            self.send_error(HTTPStatus.NOT_FOUND)

        def _body(self) -> bytes:
            size = int(self.headers.get("Content-Length") or 0)
            if size > LIMIT:
                raise UserError("File too large (the limit is 40 MB).")
            return self.rfile.read(size)

        def _post(self):
            path = urlsplit(self.path)
            body = self._body()
            if path.path == "/api/art":
                name = parse_qs(path.query).get("name", ["art.png"])[0]
                return self._json({"file": workshop.receive_art(name, body)})
            data = json.loads(body or b"{}")
            if path.path == "/api/pair":
                watch.pair(data.get("address", ""), data.get("code", ""))
                return self._json({"message": self._t("Paired. Now connect using the address on the main screen.")})
            if path.path == "/api/connect":
                watch.connect(data.get("address", ""))
                return self._json({"message": self._t("Watch connected.")})
            cfg = options.check(data)
            if path.path == "/api/draw":
                with _drawing:
                    return self._json(preview.data(engine.build(cfg), editing=True))
            if path.path == "/api/save":
                return self._json({"message": self._t("Saved as {file}", file=workshop.save(cfg).name), "faces": workshop.faces()})
            if path.path == "/api/apk":
                return self._json({"message": self._t("APK ready: {file}", file=f"output/{workshop.build(cfg).name}")})
            if path.path == "/api/install":
                serial = watch.choose()
                watch.install(workshop.build(cfg), serial)
                watch.activate(wff.package(cfg), serial)
                return self._json({"message": self._t("It is on your wrist.")})
            self.send_error(HTTPStatus.NOT_FOUND)

    return Handler


def make_server(folder: Path, port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), _make_handler(Workshop(folder)))


def run(folder: Path, port: int = 8123, browser: bool = True) -> None:
    try:
        server = make_server(folder, port)
    except OSError:
        server = make_server(folder)  # port in use: take any free one
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Editor at {url}\nYour files are kept in {folder.resolve()}\nPress Ctrl+C to close.")
    if browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
