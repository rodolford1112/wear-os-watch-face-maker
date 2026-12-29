"""Talks to the watch through adb, over Wi-Fi."""

from __future__ import annotations

import re
from pathlib import Path

from .i18n import UserError
from .tools import adb, run

SURFACE = "com.google.android.wearable.app.DEBUG_SURFACE"
ADDRESS = re.compile(r"[\w.-]+:\d{2,5}")


def _check(address: str) -> str:
    if not ADDRESS.fullmatch(address):
        raise UserError("Type the address as shown on the watch, for example {example}.", example="192.168.0.10:37123")
    return address


def pair(address: str, code: str) -> None:
    out = run(adb(), "pair", _check(address), stdin=code + "\n", seconds=40)
    if "Successfully" not in out:
        raise UserError("The watch refused to pair:\n{detail}", detail=out.strip())


def connect(address: str) -> None:
    out = run(adb(), "connect", _check(address), seconds=40)
    if "connected to" not in out:
        raise UserError("Could not connect to {address}. Check that the watch screen is on and that the port is the one "
                        "on the main Wireless debugging screen.\n{detail}", address=address, detail=out.strip())


def devices() -> list[str]:
    lines = run(adb(), "devices", seconds=40).splitlines()[1:]
    return [line.split()[0] for line in lines if line.strip().endswith("device")]


def choose(serial: str | None = None) -> str:
    """Find the connected watch, without mistaking a phone on the same computer for it."""
    found = [serial] if serial else devices()
    watches = [s for s in found if "watch" in run(adb(), "-s", s, "shell", "getprop", "ro.build.characteristics", seconds=20)]
    if not watches:
        raise UserError("No watch connected. Connect first, using the address on the main Wireless debugging screen.")
    if len(watches) > 1 and len({_hardware_id(s) for s in watches}) > 1:
        raise UserError("There is more than one watch. Use --serial with one of these: {names}", names=", ".join(watches))
    return watches[0]


def _hardware_id(serial: str) -> str:
    return run(adb(), "-s", serial, "shell", "getprop", "ro.serialno", seconds=20).strip()


def install(apk: Path, serial: str) -> None:
    try:
        run(adb(), "-s", serial, "install", "-r", apk)
    except UserError as error:
        if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in str(error):
            raise UserError("{name} is already on the watch, signed with another key. "
                            "Uninstall the old one on the watch and try again.", name=apk.stem) from None
        raise


def activate(package: str, serial: str) -> None:
    out = run(adb(), "-s", serial, "shell", "am", "broadcast", "-a", SURFACE,
              "--es", "operation", "set-watchface", "--es", "watchFaceId", package, seconds=40)
    if "result=1" not in out:
        raise UserError("Installed, but could not be activated. Pick the watch face from the list on the watch.\n{detail}",
                        detail=out.strip())
