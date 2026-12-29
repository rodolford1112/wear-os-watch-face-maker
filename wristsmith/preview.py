"""Takes the dial to the browser: for the editor and for the preview page."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from . import widgets
from .engine import FRAMES, Dial
from .wff import resources

WEB = Path(__file__).parent / "web"


def _data_url(image) -> str:
    ready = getattr(image, "data_url", None)  # a picture that did not change is not compressed again
    if ready:
        return ready
    memory = io.BytesIO()
    image.save(memory, "WEBP", quality=86, method=2)
    image.data_url = "data:image/webp;base64," + base64.b64encode(memory.getvalue()).decode()
    return image.data_url


def data(m: Dial, editing: bool = False) -> dict:
    """Everything web/dial.js needs to draw. The editor also gets the artwork apart, to move it by hand."""
    light, time = m.cfg["light"], m.cfg["time"]
    return {
        "name": m.cfg["general"]["name"],
        "images": {name: _data_url(i) for name, i in {**resources(m), **(m.pieces if editing else {})}.items()},
        "frames": len(m.frames),
        "poses": FRAMES,
        "light": {k: light[k] for k in ("travel", "max_tilt")},
        "info": {**m.cfg["info"], "items": m.pills()},
        "ambient": m.cfg["ambient"],
        "time": {"digital": m.digital, "analog": m.analog, "x": time["x"], "y": time["y"], "format": time["format"]},
        "widgets": [{"x": w.cfg["x"], "y": w.cfg["y"], "parts": w.parts} for w in m.widgets],
        "effects": {place: [{"sprites": e.sprites, "mask": m.mask(e), "number": int(e.sprites[0]["resource"].split("_")[1])} for e in m.effects_at(place)] for place in ("background", "under", "over")},
        "layers": {place: [{"sprite": i.sprite, "lit": i.shape if i.lit else None} for i in m.floating(place)] for place in ("float", "top")},
        "samples": {name: sample for name, (_, sample) in {**widgets.TOKENS, **{f"{k} amount": v for k, v in widgets.SOURCES.items()}}.items()},
        "boxes": m.boxes,
        "pivots": {name: hand.pivot for name, hand in m.hands.items()},
    }


def page(dials: list[Dial]) -> str:
    """A single HTML file that needs neither the internet nor other files."""
    content = json.dumps([data(m) for m in dials], ensure_ascii=False).replace("</", "<\\/")
    return ((WEB / "preview.html").read_text("utf-8")
            .replace("/*DIAL_JS*/", (WEB / "dial.js").read_text("utf-8"))
            .replace("/*DATA*/[]", content))
