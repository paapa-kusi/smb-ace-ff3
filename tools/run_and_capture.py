#!/usr/bin/env python3
"""Play the Director's Cut movie on your own SMB1 ROM in Mesen 2 and record it.

The input is build/smb1_ace_ff3_director_cut.fm2 and nothing else: controller buttons from
power-on, no script that reacts to the game, nothing poked into RAM. Everything on screen is
Mesen's 2C02 output. RAM is only read back, to check that the run ended like the 6502 model.

    assets/demo.gif, bahamut.png, particle_beam.png, boss_death.png
    assets/input_map.png                    every button of the movie in one picture
    assets/full_run_directors_cut.mp4       every frame, with sound (Windows and ffmpeg)

The GIF and the video show the controllers beside the picture, see tools/input_display.py.

    --play   the other mode: the movie types the engine in, then controller 1 is yours and
             tools/pad2_streamer.lua answers the engine's requests on controller port 2
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

import asm6502
import choreography
import compile_streams
import director
import encode_ace_inputs as ace
import input_display
import mesen
import record_video
import romfile

ASSETS = romfile.ROOT / "assets"


class Show:
    """The finished movie and what happens when, in rows from power-on."""

    def __init__(self, chr_rom: bytes):
        if not (director.CUT.exists() and director.EVENTS.exists()):
            raise SystemExit("no movie yet: run tools/director.py")
        d = json.loads(director.EVENTS.read_text())
        streams = compile_streams.build(verbose=False)
        now = director.fingerprint(asm6502.build(verbose=False), streams)
        if d.get("made_from") != now:
            raise SystemExit("the movie is older than the sources: run tools/director.py")
        self.rows = [ace.fm2_to_pads(r) for r in ace.read_fm2(director.CUT)[1]]
        self.mark, self.ram = d["mark"], bytes.fromhex(d["ram"])
        self.battle = self.mark["battle"]
        self.events = [(self.battle + f, name, boss, party) for f, name, boss, party in d["events"]]
        self.last = self.battle + d["frames"] - 2      # the last row whose result is in RAM
        names = {n: s.name for n, s in choreography.streams().items()}
        self.input = input_display.Display(self.rows, self.mark, self.events, streams, names, chr_rom)

    def at(self, name, k=0):
        return [f for f, n, *_ in self.events if n.startswith(name)][k]


def report(show: Show) -> None:
    quiet = ("OUT", "BACK", "MENU")
    for f, name, boss, party in show.events:
        if not name.startswith(quiet):
            print(f"  row {f:5}  {name:12} boss {boss:5}   party " + " ".join(f"{p:4}" for p in party))


# ---- pictures --------------------------------------------------------------------------------------
def enlarge(p: np.ndarray) -> Image.Image:
    return Image.fromarray(p).resize((512, 480), Image.NEAREST)


def write_gif(path: Path, count: int, picture, ms: list[int]) -> None:
    """picture(i) -> an RGB array. Shared palette, and only the pixels that changed."""
    pack = lambda a: a[..., 0].astype(np.uint32) << 16 | a[..., 1].astype(np.uint32) << 8 | a[..., 2]
    keys = np.zeros(0, np.uint32)
    for i in range(count):
        keys = np.union1d(keys, pack(picture(i)))
    clear = len(keys)
    if clear >= 255:
        raise SystemExit(f"{clear} colours: not a plain NES picture")
    pal = b"".join(int(k).to_bytes(3, "big") for k in keys).ljust(768, b"\0")
    images, durations, last = [], [], None
    for i in range(count):
        idx = np.searchsorted(keys, pack(picture(i))).astype(np.uint8)
        if last is not None and (idx == last).all():
            durations[-1] += ms[i]
            continue
        shown = idx if last is None else np.where(idx == last, clear, idx).astype(np.uint8)
        last = idx
        im = Image.fromarray(shown, "P")
        im.putpalette(pal)
        images.append(im)
        durations.append(ms[i])
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0,
                   transparency=clear, disposal=1, optimize=False)


def cut(show: Show) -> list[tuple[int, int, int]]:
    """The demo: (first row, last row, step). Step 2 is real time, larger steps are faster."""
    at, m = show.at, show.mark
    clip = lambda name, a, b, k=0, step=2: (at(name, k) + a, at(name, k) + b, step)
    return sorted([                                    # in the order of this battle
        (3330, 3466, 2),                               # World 1-2, up to the glitch
        (3466, m["battle"], 30),                       # typing: 26 seconds in about two
        (m["battle"] + 20, m["battle"] + 180, 5),      # the menu
        clip("THROW", 16, 130),
        clip("BAHAMUT", 24, 250),
        clip("BEAM", 60, 230),                         # the sweeping beam
        clip("PHASE 2", 0, 100),
        clip("BARRIER", 10, 100, step=3),
        clip("FLARE 2", 30, 200),
        clip("PHASE 3", 0, 125),
        clip("DOUBLE", 50, 200),
        clip("ARISE", 20, 110),
        clip("DEATH", 0, 225),
        clip("CHEER", 0, 200),
    ])


def play_window(exe: Path, rom: Path) -> None:
    flags = [f"--{k}={v}" for k, v in mesen.FOUR_SCORE.items()]
    keys = mesen.KEYS_TEXT if mesen.prepare_window(exe) else "as set up for player 1 in your Mesen"
    print("Mesen plays the movie (about 85 seconds; fast forward works), then controller 1 is yours.")
    print(f"Keys: {keys}")
    subprocess.run([str(exe), "--doNotSaveSettings", *flags, str(rom.resolve()), str(director.STREAMER)])


def contact_sheet(shot, show: Show, path: Path, every=40) -> None:
    keep = list(range(show.battle, show.last, every))
    s = Image.new("RGB", (10 * 256, -(-len(keep) // 10) * 240))
    for i, r in enumerate(keep):
        s.paste(Image.fromarray(shot(r)), (i % 10 * 256, i // 10 * 240))
    s.save(path)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rom", help="your SMB1 dump (default: found in roms/ or here)")
    p.add_argument("--mesen", help="Mesen 2 executable (default: $MESEN, .tools/, PATH)")
    p.add_argument("--fetch-mesen", action="store_true", help="download Mesen 2.1.1 into .tools/ if missing")
    p.add_argument("--play", action="store_true", help="open Mesen's window and play the battle yourself")
    p.add_argument("--no-video", action="store_true", help="skip the MP4")
    p.add_argument("--sheet", action="store_true", help="also write build/contact_sheet.png")
    a = p.parse_args()
    rom = romfile.load(a.rom)
    exe = mesen.find(a.mesen, a.fetch_mesen)
    if a.play:
        return play_window(exe, rom.path)

    show, first = Show(rom.chr), mesen.OFFSET
    clips = cut(show)                                  # fails now if the battle lacks a scene
    print(f"Mesen: {show.last + 1} frames from power-on, controller input only ...", flush=True)
    img, ram = mesen.play(exe, rom.path, show.rows, range(first, show.last + 1), [show.battle, show.last])
    shot = lambda r: img[r - first]

    code = asm6502.build(verbose=False)["ff3_director_core"]["code"]
    if ram[show.battle][0x300 : 0x300 + len(code)] != code:
        raise SystemExit("payload did NOT arrive in $0300-$07FF")
    print(f"payload in $0300-$07FF after the ACE: {len(code)} bytes, identical")
    differ = director.differences(show.ram, ram[show.last])
    if differ:
        raise SystemExit(f"the battle did not end like the 6502 model: {differ}")
    print("RAM at the end: the same battle as in the 6502 model")
    report(show)
    if a.sheet:
        contact_sheet(shot, show, romfile.BUILD / "contact_sheet.png")

    ASSETS.mkdir(exist_ok=True)
    for name, row in dict(bahamut=show.at("BAHAMUT") + STILLS["bahamut"],
                          particle_beam=show.at("BEAM") + STILLS["particle_beam"],
                          boss_death=show.at("DEATH") + STILLS["boss_death"]).items():
        enlarge(shot(row)).save(ASSETS / f"{name}.png", optimize=True)
    show.input.save_map(ASSETS / "input_map.png")
    shown = [r for lo, hi, step in clips for r in range(lo, hi, step)]
    ms = [(30, 30, 40)[i % 3] for i in range(len(shown))]          # two NES frames are 33.3 ms
    gif = ASSETS / "demo.gif"
    write_gif(gif, len(shown), lambda i: show.input.beside(shot(shown[i]), shown[i]), ms)
    size = gif.stat().st_size / 1e6
    print(f"{gif.name}: {sum(ms) / 1000:.1f} s, {size:.2f} MB")
    if size >= 10:
        raise SystemExit("demo.gif is over 10 MB")

    if a.no_video:
        return
    if os.name != "nt" or not shutil.which("ffmpeg"):
        print("no video: that needs Windows and ffmpeg on PATH")
        return
    record_video.record(exe, rom.path, show.rows, (show.input.beside(shot(r), r) for r in range(first, show.last + 1)),
                        first, show.last, ram[show.last],
                        ASSETS / "full_run_directors_cut.mp4")


STILLS = dict(bahamut=140, particle_beam=190, boss_death=130)       # frames after the request

if __name__ == "__main__":
    main()
