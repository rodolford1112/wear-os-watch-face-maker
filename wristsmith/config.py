"""Reading and writing the .toml files, variants included."""

from __future__ import annotations

import json
import tomllib
from copy import deepcopy
from pathlib import Path
from typing import Any

from .i18n import UserError
from . import effects, layers, widgets
from .options import SECTIONS, check

FILES = (("art", "file"), ("background", "image"), ("time", "font"), ("numerals", "font"))


def read(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        raise UserError("File not found: {path}.", path=path) from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise UserError("{file}: invalid TOML. {detail}", file=path.name, detail=error) from None


def _merge(base: dict, over: dict) -> dict:
    merged = deepcopy(base)
    for section, values in over.items():
        if isinstance(values, dict) and isinstance(merged.get(section), dict):
            merged[section].update(values)
        else:
            merged[section] = values
    return merged


def variants(path: str | Path) -> list[str]:
    """Names of the variants in a file. Empty if it holds a single dial."""
    return list(read(Path(path)).get("variants", {}))


def load(path: str | Path, variant: str | None = None) -> dict[str, dict[str, Any]]:
    """The complete settings, with every path already absolute."""
    path = Path(path)
    data = read(path)
    available = data.pop("variants", {})
    if variant:
        if variant not in available:
            raise UserError("{file} has no variant {variant}. Available: {names}.", file=path.name,
                            variant=repr(variant), names=", ".join(available) or "-")
        extra = deepcopy(available[variant])
        suffix = extra.pop("name", variant)
        data = _merge(data, extra)
        general = data.setdefault("general", {})
        general["name"] = f"{general.get('name', path.stem)} {suffix}"
        general["id"] = f"{general.get('id', path.stem)}_{variant}"
    try:
        cfg = check(data)
    except UserError as error:
        raise UserError("{file}: {detail}", file=path.name, detail=error) from None
    return resolve_paths(cfg, path.parent)


def load_all(path: str | Path, only: list[str] | None = None) -> list[dict]:
    names = only or variants(path)
    return [load(path, v) for v in names] if names else [load(path)]


def files(cfg: dict):
    """(group of options, name) of everything that may be a path."""
    yield from ((cfg[section], name) for section, name in FILES)
    yield from ((layer, "file") for layer in cfg["layers"])


def resolve_paths(cfg: dict, folder: Path) -> dict:
    for group, name in files(cfg):
        value = group[name]
        if value and (name != "font" or value.lower().endswith((".ttf", ".otf"))):
            group[name] = str((folder / value).resolve())
    return cfg


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(v)}" for k, v in value.items()) + " }"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, float):
        return repr(round(value, 4))
    if isinstance(value, int):
        return str(value)
    return json.dumps(value, ensure_ascii=False)  # JSON escapes are valid TOML


def dump(cfg: dict[str, dict[str, Any]]) -> str:
    """TOML with only what differs from the defaults, so the file stays short."""
    parts = []
    for section, options in SECTIONS.items():
        lines = [
            f"{o.name} = {_toml_value(cfg[section][o.name])}"
            for o in options
            if section == "general" or cfg[section][o.name] != o.default
        ]
        if lines:
            parts.append(f"[{section}]\n" + "\n".join(lines))
    for section, usual_of, always in (("layers", lambda i: layers.defaults(), ("file",)), ("effects", lambda i: effects.defaults(i["kind"]), ("kind",)),
                                      ("widgets", lambda i: widgets.defaults(i["kind"], i["style"]), ("kind", "style", "x", "y"))):
        parts += [_block(section, item, usual_of(item), always) for item in cfg[section]]
    return "\n\n".join(parts) + "\n"


def _block(section: str, item: dict, usual: dict, always: tuple[str, ...]) -> str:
    lines = [f"{name} = {_toml_value(value)}" for name, value in item.items() if name in always or value != usual[name]]
    return f"[[{section}]]\n" + "\n".join(lines)
