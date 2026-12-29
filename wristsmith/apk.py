"""From a finished dial to a signed APK."""

from __future__ import annotations

import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from . import wff
from .engine import Dial
from .i18n import UserError
from .tools import Tools, home, java, locate, run

ALIAS = "wristsmith"
_creating_key = threading.Lock()


def signing_key() -> tuple[Path, Path]:
    """The signing key and its password file. Created on first use, on this computer only.

    Android only updates an app when the key is the same: keep a copy of the folder.
    """
    key, password = home() / "key.p12", home() / "key.password"
    with _creating_key:
        if key.is_file() and password.is_file():
            return key, password
        if key.is_file():
            raise UserError("Found {path}, but its password file {name} is missing.", path=key, name=password.name)
        home().mkdir(parents=True, exist_ok=True)
        password.touch(mode=0o600)
        password.write_text(secrets.token_urlsafe(24), "utf-8")
        run(java("keytool"), "-genkeypair", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:file", password, "-alias", ALIAS, "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000", "-dname", "CN=Wristsmith")
        key.chmod(0o600)
        return key, password


def _validate(tools: Tools, xml: Path, version: int) -> None:
    if not tools.validator:
        return
    out = run(java(), "-jar", tools.validator, version, xml)
    if "PASSED" not in out:
        raise UserError("Google's validator refused the XML:\n{detail}", detail=out.strip())


def build(m: Dial, output: Path) -> Path:
    """Validate, package, align and sign. Returns the path of the APK."""
    tools = locate()
    key, password = signing_key()
    output.mkdir(parents=True, exist_ok=True)
    final = output / f'{m.cfg["general"]["id"]}.apk'
    with tempfile.TemporaryDirectory(prefix="wristsmith-") as temporary:
        folder = Path(temporary)
        wff.export(m, folder)
        _validate(tools, folder / "res/raw/watchface.xml", wff.version(m))
        run(tools.aapt2, "compile", "--dir", folder / "res", "-o", folder / "res.zip")
        run(tools.aapt2, "link", "-I", tools.android, "--manifest", folder / "AndroidManifest.xml",
            "-o", folder / "raw.apk", folder / "res.zip")
        run(tools.zipalign, "-f", "4", folder / "raw.apk", folder / "aligned.apk")
        run(java(), "-jar", tools.apksigner, "sign", "--ks", key, "--ks-pass", f"file:{password}",
            "--out", folder / "signed.apk", folder / "aligned.apk")
        run(java(), "-jar", tools.apksigner, "verify", "--min-sdk-version", "33", folder / "signed.apk")
        shutil.move(folder / "signed.apk", final)
    return final
