"""Run controller rows through Mesen 2 without a window and get pictures and RAM back."""
from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LUA = Path(__file__).with_name("mesen_play.lua")
LOCAL = ROOT / ".tools" / "mesen" / "Mesen.exe"
RELEASE = "https://github.com/SourMesen/Mesen2/releases/download/2.1.1/Mesen_2.1.1_Windows.zip"
RELEASE_SHA256 = "23ccc2bc060b663c68dad3a8c5d6da7d23a50f872d04f135bafa2b04ff7d5cbe"

# FM2 row that Mesen's first input poll gets (rows 0 and 1 pass before the first poll).
OFFSET = 2
SETTINGS = {
    "nes.region": "Ntsc",
    "nes.ramPowerOnState": "AllZeros",
    "nes.randomizeCpuPpuAlignment": "false",
    "nes.randomizeMapperPowerOnState": "false",
    "nes.consoleType": "Nes001",
    "nes.disablePpuReset": "false",
    "nes.autoConfigureInput": "false",
    "nes.port1.type": "NesController",
    "nes.port2.type": "NesController",
    "nes.expPort.type": "None",
}
# The Director's Cut: a Four Score, whose controllers 2 and 4 share $4017.
FOUR_SCORE = SETTINGS | {
    "nes.port1.type": "FourScore",
    **{f"nes.port1{p}.type": "NesController" for p in "ABCD"},
    "nes.port2.type": "None",
}


# Keys for a Mesen copy that has never been set up (Avalonia key numbers).
KEYS = dict(Up=24, Down=26, Left=23, Right=25, A=62, B=44, Start=66, Select=60)
KEYS_TEXT = "arrow keys, S = A, A = B"


def prepare_window(exe: Path) -> bool:
    """Give the private copy in .tools/ keys, so it skips the setup wizard. True if ours."""
    if exe.resolve() != LOCAL.resolve():
        return False
    cfg = exe.with_name("settings.json")
    old = json.loads(cfg.read_text(encoding="utf-8-sig")) if cfg.exists() else {}
    nes = old.setdefault("Nes", {})
    old.setdefault("Preferences", {}).setdefault("AutomaticallyCheckForUpdates", False)
    # A Four Score's first controller has keys of its own; whatever is already set stays.
    first = nes.setdefault("Port1", {"Type": "NesController", "Mapping1": KEYS})
    sub = nes.setdefault("Port1A", {})
    if not any((sub.get("Mapping1") or {}).get(k) for k in KEYS):
        sub |= {"Type": "NesController", "Mapping1": first.get("Mapping1") or KEYS}
        cfg.write_text(json.dumps(old, indent=2), encoding="utf-8")
    return True


def find(explicit: str | None = None, fetch=False) -> Path:
    for c in (explicit, os.environ.get("MESEN"), LOCAL, shutil.which("Mesen")):
        if c and Path(c).is_file():
            return Path(c).resolve()       # "./Mesen" would lose its "./"
    if fetch and platform.system() == "Windows":
        print("downloading Mesen 2.1.1 ...")
        data = urllib.request.urlopen(RELEASE).read()
        if hashlib.sha256(data).hexdigest() != RELEASE_SHA256:
            raise SystemExit("Mesen download does not match its published SHA-256")
        LOCAL.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            LOCAL.write_bytes(z.read("Mesen.exe"))
        return LOCAL
    raise SystemExit(
        "Mesen 2 not found. Pass --mesen <path>, set $MESEN, or use --fetch-mesen on Windows "
        "(downloads the official 2.1.1 release into .tools/)."
    )


def play(exe: Path, rom: Path, rows, pics=(), ram_rows=(), offset=OFFSET, timeout=900):
    """rows: (p1, p2) or (p1, p2, p3, p4) per frame, one kind for the whole run. Returns (pictures as N x 240 x 256 x 3, {row: 2 KB RAM})."""
    four = len(rows[0]) == 4
    pics, ram_rows = sorted(set(pics)), sorted(set(ram_rows))
    with tempfile.TemporaryDirectory(prefix="ace_mesen_") as tmp:
        tmp = Path(tmp)
        # A private home: Mesen reads settings.json beside its executable, so nothing in the
        # user's own Mesen folder is read or changed.
        run = tmp / exe.name
        shutil.copy2(exe, run)
        (tmp / "settings.json").write_text(json.dumps({"Debug": {"ScriptWindow": {"AllowIoOsAccess": True}}}))
        (tmp / "rows.txt").write_text("".join(bytes(r).hex(" ") + "\n" for r in rows))
        (tmp / "pics.txt").write_text("".join(f"{r}\n" for r in pics))
        (tmp / "ramrows.txt").write_text("".join(f"{r}\n" for r in ram_rows))
        env = dict(os.environ, ACE_ROWS=str(tmp / "rows.txt"), ACE_PICS=str(tmp / "pics.txt"),
                   ACE_RAMROWS=str(tmp / "ramrows.txt"), ACE_OUT=str(tmp / "pics.bin"),
                   ACE_RAM=str(tmp / "ram.bin"), ACE_OFFSET=str(offset))
        cmd = [str(run), "--testrunner", f"--timeout={timeout}"]
        cmd += [f"--{k}={v}" for k, v in (FOUR_SCORE if four else SETTINGS).items()]
        cmd += [str(LUA), str(Path(rom).resolve())]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout + 30)
        if r.returncode or not (tmp / "ram.bin").exists():
            raise SystemExit(f"Mesen failed ({r.returncode}): {r.stdout}{r.stderr}")
        img = np.fromfile(tmp / "pics.bin", np.uint8).reshape(-1, 240, 256, 3)
        ram = (tmp / "ram.bin").read_bytes()
    if len(img) != len(pics) or len(ram) != 2048 * len(ram_rows):
        raise SystemExit("Mesen stopped early")
    return img, {r: ram[i * 2048 : (i + 1) * 2048] for i, r in enumerate(ram_rows)}
