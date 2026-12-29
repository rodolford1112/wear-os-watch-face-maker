"""Finds or downloads the Android tools: aapt2, zipalign, apksigner, adb and the validator."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .i18n import UserError

GOOGLE = "https://dl.google.com/android/repository/"
VALIDATOR = "https://github.com/google/watchface/releases/download/latest/wff-validator.jar"
# What people type to run the program: the .exe has no Python around it.
COMMAND = "Wristsmith.exe" if getattr(sys, "frozen", False) else "python -m wristsmith"
LICENSE = "https://developer.android.com/studio/terms"

# SHA-1 sums published by Google in repository2-3.xml.
PLATFORM = ("platform-34-ext7_r03.zip", "1f2e9478d6a7601425ceaa553311dc43191f103d")
BY_SYSTEM = {
    "win32": (
        ("build-tools_r34-windows.zip", "62cfde1b6fcc3ad12a4d2ba1b537e752768bfd47"),
        ("platform-tools_r37.0.4-win.zip", "1f41bf0a29e264e62226a9800c7e5b7c0f2b39e8")),
    "linux": (
        ("build-tools_r34-linux.zip", "d6d58e0c6925a9e4d9a541e84cd1f405c2f9d2a9"),
        ("platform-tools_r37.0.4-linux.zip", "ea47cb02c83c6194957d618fe62c3d68bccd7f38")),
    "darwin": (
        ("build-tools_r34-macosx.zip", "00e1301387028f33753e38274401694e1a27c62f"),
        ("platform-tools_r37.0.4-darwin.zip", "d3a7b6bec229a1f6d4a820ca5b22eefbafdeb08f")),
}
EXE = ".exe" if sys.platform == "win32" else ""


@dataclass(frozen=True)
class Tools:
    aapt2: Path
    zipalign: Path
    apksigner: Path  # .jar
    android: Path  # android.jar
    validator: Path | None


def home() -> Path:
    """Folder with the downloaded tools and the signing key."""
    return Path(os.environ.get("WRISTSMITH_HOME") or Path.home() / ".wristsmith")


def _sdk() -> Path | None:
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(variable) and Path(os.environ[variable]).is_dir():
            return Path(os.environ[variable])
    return None


def _version(folder: Path) -> tuple[int, ...]:
    return tuple(int(p) for p in folder.name.replace("-", ".").split(".") if p.isdigit())


def locate() -> Tools:
    """Prefer what `setup` downloaded, then the Android Studio SDK if there is one."""
    downloaded = home() / "tools"
    pairs = [(downloaded / "build-tools", downloaded / "platform")]
    if sdk := _sdk():
        versions = sorted((p for p in (sdk / "build-tools").glob("*") if p.is_dir()), key=_version, reverse=True)
        platforms = sorted((sdk / "platforms").glob("android-*"), key=_version, reverse=True)
        pairs += [(b, p) for b in versions[:1] for p in platforms[:1]]
    validator = downloaded / "wff-validator.jar"
    for build_tools, platform in pairs:
        found = Tools(
            build_tools / f"aapt2{EXE}", build_tools / f"zipalign{EXE}",
            build_tools / "lib" / "apksigner.jar", platform / "android.jar",
            validator if validator.is_file() else None)
        if all(p.is_file() for p in (found.aapt2, found.zipalign, found.apksigner, found.android)):
            return found
    raise UserError("The Android tools are missing. Run: {command} setup", command=COMMAND)


def adb() -> Path:
    candidates = [home() / "tools" / "platform-tools" / f"adb{EXE}"]
    if sdk := _sdk():
        candidates.append(sdk / "platform-tools" / f"adb{EXE}")
    if found := shutil.which("adb"):
        candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            return path
    raise UserError("Could not find adb. Run: {command} setup", command=COMMAND)


def java(program: str = "java") -> str:
    if os.environ.get("JAVA_HOME"):
        path = Path(os.environ["JAVA_HOME"]) / "bin" / f"{program}{EXE}"
        if path.is_file():
            return str(path)
    if found := shutil.which(program):
        return found
    raise UserError("Java is missing (JDK 17 or newer). Get it at https://adoptium.net and reopen the terminal.")


def run(*command, stdin: str | None = None, seconds: int = 180) -> str:
    """Run and return the output. On failure, the output becomes the error message."""
    program = Path(str(command[0])).name
    try:
        r = subprocess.run([str(c) for c in command], input=stdin, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=seconds)
    except subprocess.TimeoutExpired:
        raise UserError("{program} did not answer within {seconds} s.", program=program, seconds=seconds) from None
    except OSError as error:
        raise UserError("Could not run {program}: {detail}", program=program, detail=error) from None
    if r.returncode:
        raise UserError("{program} failed:\n{detail}", program=program, detail=r.stdout.strip())
    return r.stdout


def _download(url: str, target: Path, sha1: str | None) -> None:
    partial = target.with_suffix(".partial")
    digest = hashlib.sha1()
    request = urllib.request.Request(url, headers={"User-Agent": "wristsmith"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as file:
            while block := response.read(1 << 20):
                file.write(block)
                digest.update(block)
    except OSError as error:
        partial.unlink(missing_ok=True)
        raise UserError("Could not download {url}: {detail}", url=url, detail=error) from None
    if sha1 and digest.hexdigest() != sha1:
        partial.unlink()
        raise UserError("{name} arrived different from the original. Nothing was installed; try again.", name=target.name)
    partial.replace(target)


def _install_zip(name: str, sha1: str, target: Path, say) -> None:
    if target.is_dir():
        say(f"  {target.name}: already there")
        return
    say(f"  {target.name}: downloading {name}")
    archive = target.parent / name
    _download(GOOGLE + name, archive, sha1)
    staging = target.parent / f"{target.name}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    with zipfile.ZipFile(archive) as file:
        file.extractall(staging)
    inside = next(p for p in staging.iterdir() if p.is_dir())  # each package holds a single folder
    if sys.platform != "win32":  # zipfile does not keep the executable permission
        for program in ("aapt2", "zipalign", "adb"):
            if (inside / program).is_file():
                (inside / program).chmod(0o755)
    inside.replace(target)
    shutil.rmtree(staging)
    archive.unlink()


def setup(say=print) -> None:
    """Download everything to the program folder. Any SDK already installed is left alone."""
    if sys.platform not in BY_SYSTEM:
        raise UserError("No ready-made tools for {system}. Install the Android SDK and set ANDROID_HOME.", system=sys.platform)
    java()
    java("keytool")
    folder = home() / "tools"
    folder.mkdir(parents=True, exist_ok=True)
    build, platform_tools = BY_SYSTEM[sys.platform]
    _install_zip(*build, folder / "build-tools", say)
    _install_zip(*PLATFORM, folder / "platform", say)
    _install_zip(*platform_tools, folder / "platform-tools", say)
    if not (folder / "wff-validator.jar").is_file():
        say("  Watch Face Format validator: downloading")
        _download(VALIDATOR, folder / "wff-validator.jar", None)
    say(f"Done. The tools are in {folder}")
