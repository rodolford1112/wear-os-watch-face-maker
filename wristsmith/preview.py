"""Takes the dial to the browser: for the editor and for the preview page."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from .engine import FRAMES, Dial
from .wff import resources

WEB = Path(__file__).parent / "web"


def _data_url(image) -> str:
    memory = io.BytesIO()
    image.save(memory, "WEBP", quality=86, method=2)
    return "data:image/webp;base64," + base64.b64encode(memory.getvalue()).decode()


def data(m: Dial) -> dict:
    """Everything web/dial.js needs to draw."""
    light, time = m.cfg["light"], m.cfg["time"]
    return {
        "name": m.cfg["general"]["name"],
        "images": {name: _data_url(i) for name, i in resources(m).items()},
        "frames": len(m.frames),
        "poses": FRAMES,
        "light": {k: light[k] for k in ("travel", "max_tilt")},
        "info": {**m.cfg["info"], "items": m.pills()},
        "ambient": m.cfg["ambient"],
        "time": {"digital": m.digital, "analog": m.analog, "y": time["y"], "format": time["format"]},
        "pivots": {name: hand.pivot for name, hand in m.hands.items()},
    }


def page(dials: list[Dial]) -> str:
    """A single HTML file that needs neither the internet nor other files."""
    content = json.dumps([data(m) for m in dials], ensure_ascii=False).replace("</", "<\\/")
    return ((WEB / "preview.html").read_text("utf-8")
            .replace("/*DIAL_JS*/", (WEB / "dial.js").read_text("utf-8"))
            .replace("/*DATA*/[]", content))
