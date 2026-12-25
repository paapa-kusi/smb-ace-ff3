"""Runs the Director's Cut without an emulator: loader, overlays, battle, both controllers.

`Console` starts where stage 0 jumps into the loader and feeds the real movie rows to the real
code, one row per frame. After that a player (controller 1) and a streamer (controllers 2 and 4)
take over. The rows it hands out are the movie: this is how the .fm2 is made, and the emulators
replay it frame by frame.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random

import asm6502
import choreography
import compile_streams
import encode_ace_inputs as ace
from nes6502 import FRAME, VBLANK, NES

A, B, UP, DOWN = 0x80, 0x40, 0x08, 0x04
FIGHT, THROW, GUARD, NONE, CURAJA, ARISE, FLARE, BAHAMUT = range(8)
HELP = -1       # ARISE if somebody is down and nobody sees to it yet, else CURAJA


class Console:
    def __init__(self, units, streams, movie):
        self.units, self.sym = units, units["ff3_director_core"]["sym"]
        self.streamer = compile_streams.Streamer(streams)
        self.player = None
        self.rows = []                  # what was on the four controllers, from the battle on
        side = units["ff3_director_side"]
        n = self.nes = NES(((0x80, 0xC6), (0x300, 0x800), (0x20, 0x30),
                            (side["org"], side["org"] + len(side["code"]))))
        for a, v in movie.cells.items():
            n.ram[a] = v
        n.pc, n.mask, n.sp0_armed, n.sp0 = 0x80, 0x1E, True, 1
        n.oam[0], n.cyc, n.edge, n.vbl = 0x18, VBLANK + 33 * 341 / 3, FRAME, 0
        self._load = movie.pads[movie.mark["overlay1"] - movie.handoff :]
        n.on_frame = lambda _: self._load.pop(0) if self._load else (0, 0)
        for _ in range(2):              # the painting overlay, then the engine
            n.run(lambda n: n.pc == 0x300)
            self.painted = bytes(n.vram), bytes(n.ram)
            n.step()
        self.leftover = len(self._load)
        n.strict_scroll = True
        n.on_frame = self._frame

    def __getitem__(self, name):
        return self.nes.ram[self.sym["zp_" + name]]

    def _frame(self, n):
        four = self.streamer(len(self.rows), self["frame"], self["req"], self["on"])
        p1 = self.player(self) if self.player else 0
        self.rows.append((p1, four[0], 0, four[1]))
        return self.rows[-1]

    def hp(self, i):
        return self.nes.ram[self.sym["zp_hp_lo"] + i] | self.nes.ram[self.sym["zp_hp_hi"] + i] << 8

    def frames(self, k):
        end = self.nes.frame + k
        self.nes.run(lambda n: n.frame >= end)
        return self


class Player:
    """Plays a list of rounds through the menu, looking only at what a player can see.

    A round is four commands. It takes a little time to think, a different time for every seed;
    the engine's random numbers run on meanwhile, so each seed is another battle."""

    def __init__(self, rounds, seed=0):
        self.rounds, self.random = list(rounds), random.Random(seed)
        self.round, self.last, self.rest, self.button = -1, 9, 0, 0

    def __call__(self, c):
        if self.rest:                   # three frames down, then up again
            self.rest -= 1
            return self.button if self.rest > 7 else 0
        hero = c["hero"]
        if hero > 3 or c.nes.ram[0x200 + 4 * c.sym["S_CURSOR"]] == c.sym["OFF"]:
            self.last = 9               # not in the menu
            return 0
        if c.nes.ram[c.sym["zp_flags"] + hero] & 0x80:
            return 0
        if hero != self.last:           # somebody else's menu: let it be seen
            self.round += hero < self.last
            self.last, self.rest, self.button = hero, self.random.randrange(20, 40), 0
            return 0
        want = self.rounds[min(self.round, len(self.rounds) - 1)][hero]
        if want == HELP:
            down = any(c.nes.ram[c.sym["zp_flags"] + i] & 0x80 for i in range(4))
            seen = hero == 3 and c.nes.ram[c.sym["zp_queued"] + 2] == ARISE
            want = ARISE if down and not seen else CURAJA
        want &= 3
        self.button = A if c["cursor"] == want else DOWN if want > c["cursor"] else UP
        self.rest = 10
        return self.button


SIDE_END = 0x1E9        # a test compares it with the build


def differences(a: bytes, b: bytes) -> list[str]:
    """Where two RAM images differ, from $0000 to $07FF. Left out is the space between the side
    code and the end of the stack page: dead stack bytes, and old ones of SMB1."""
    return [f"${i:04X}: {x:02X} {y:02X}" for i, (x, y) in enumerate(zip(a, b)) if x != y and not SIDE_END <= i < 0x200]


# ---- the movie --------------------------------------------------------------------------------
SEED = 2
ROUNDS = [
    (FIGHT, THROW, BAHAMUT, FLARE),
    (THROW, FIGHT, HELP, FLARE),
    (FIGHT, THROW, FLARE, BAHAMUT),
    (THROW, THROW, HELP, BAHAMUT),
    (FIGHT, THROW, HELP, FLARE),
    (GUARD, THROW, HELP, FLARE),
    (FIGHT, THROW, HELP, FLARE),
]
CUT = ace.BUILD / "smb1_ace_ff3_director_cut.fm2"
LIVE = ace.BUILD / "smb1_ace_ff3_director_live.fm2"
EVENTS = ace.BUILD / "director_cut.json"
STREAMER = ace.BUILD / "pad2_streamer.lua"
MOVIES = ace.ROOT / "movie"             # copies in the repository: only buttons and animations, no ROM data


def build_movie(units) -> ace.Movie:
    return ace.Movie(units, kind=ace.DIRECTOR)


def rehearse(units, streams, movie, rounds=ROUNDS, seed=SEED, limit=12000):
    """Play the whole battle. -> (console, [(frame, stream name, boss HP, party HP)])"""
    names = {n: s.name for n, s in choreography.streams().items()}
    c = Console(units, streams, movie)
    c.player, log = Player(rounds, seed), c.streamer.log
    events, end = [], limit
    while len(c.rows) < end:
        c.frames(1)
        if len(log) > len(events):
            f, n = log[-1]
            events.append((f, names[n], c.hp(4), [c.hp(i) for i in range(4)]))
            if names[n].startswith("GAME") or names[n].startswith("CHEER") and events[-2][1] == names[n]:
                end = f + 2             # the cheer went round once
    return c, events


# What the movie has to show, in this order, and what else has to be in it.
SCENES = ("ROUND 1", "BEAM 1", "PHASE 2", "BARRIER", "BREAK", "PHASE 3", "CHARGE", "DOUBLE BEAM", "DEATH", "CHEER")
ALSO = ("FIGHT", "THROW", "CURAJA", "ARISE", "FLARE 2", "BAHAMUT", "LASH", "DRAIN", "KO")


def missing(events) -> list[str]:
    """What keeps a battle from being the movie. Empty: it is good."""
    names, bad, at = [n for _, n, *_ in events], [], 0
    for scene in SCENES:
        hit = next((i for i in range(at, len(names)) if names[i].startswith(scene)), None)
        if hit is None:
            bad.append(scene)
        else:
            at = hit + 1
    bad += [k for k in ALSO if not any(n.startswith(k) for n in names)]
    rounds = sum(n.startswith("ROUND") for n in names)
    return bad + [f"{rounds} rounds"] * (not 5 <= rounds <= 7)


def fingerprint(units, streams) -> str:
    """Changes with every byte that the battle is made of."""
    h = hashlib.sha256()
    for name in sorted(units):
        h.update(units[name]["code"])
    for n in sorted(streams):
        h.update(streams[n])
    return h.hexdigest()


def rows_of(movie, battle=()) -> list[tuple[int, int, int, int]]:
    """All rows from power-on, four controllers each."""
    two = [ace.fm2_to_pads(l)[:2] for l in movie.lines()]
    return [(a, b, 0, 0) for a, b in two] + list(battle)


def write_fm2(path, movie, battle=()) -> None:
    head = [h.replace("fourscore 0", "fourscore 1") for h in movie.header if not h.startswith("comment")]
    head += [
        "comment author ratnes (World 1-2 ACE, rows 0-3449); smb1-ace-ff3 (rows 3450 on)",
        *(f"comment row {r} {n}" for n, r in movie.mark.items()),
    ]
    rows = [ace.pads_to_fm2(*r) for r in rows_of(movie, battle)]
    rows[: movie.handoff] = [old[:3] + new[3:] for old, new in zip(movie.prefix_rows, rows)]     # resets
    path.write_text("\n".join(head + rows) + "\n", encoding="utf-8", newline="\n")


def write_lua(path, movie) -> None:
    """pad2_streamer.lua with the movie and the streams inside it."""
    wrap = lambda h: "\n".join(h[i : i + 96] for i in range(0, len(h), 96))
    s = (ace.ROOT / "tools" / "pad2_streamer.lua").read_text(encoding="utf-8")
    for name, data in (("MOVIE", b"".join(map(bytes, rows_of(movie)))),
                       ("STREAMS", (ace.BUILD / "streams.bin").read_bytes())):
        assert s.count(f"local {name} = nil") == 1
        s = s.replace(f"local {name} = nil", f"local {name} = [[\n{wrap(data.hex())}]]")
    s = s.replace("local BATTLE = nil", f"local BATTLE = {movie.mark['battle']}")
    path.write_text(s, encoding="utf-8", newline="\n")


def verify(movie, units, battle) -> None:
    """Read the files back and decode them like the console."""
    ace.verify(CUT, movie, units)
    ace.verify(LIVE, movie, units)
    _, rows = ace.read_fm2(CUT)
    if [ace.fm2_to_pads(r) for r in rows] != rows_of(movie, battle):
        raise SystemExit("round trip FAILED: battle rows")


def main() -> None:
    p = argparse.ArgumentParser(description="Play the battle in the 6502 model and write the movies.")
    p.add_argument("--live", action="store_true", help="only write the live movie and the streamer (quick)")
    live = p.parse_args().live
    units, streams = asm6502.build(verbose=False), compile_streams.build()
    movie = build_movie(units)
    write_fm2(LIVE, movie)
    write_lua(STREAMER, movie)
    if live:
        print(f"{STREAMER.name}: ready for a live battle")
        return
    # Any change of timing is another battle, so the seed that worked before may lose now.
    for seed in [SEED, *(s for s in range(64) if s != SEED)]:
        print(f"playing battle {seed} in the 6502 model (about a minute) ...", flush=True)
        c, events = rehearse(units, streams, movie, seed=seed)
        bad = missing(events)
        if not bad:
            break
        print(f"  not this one: {', '.join(bad)}. A better SEED in tools/director.py saves this search")
    else:
        raise SystemExit("no battle shows everything: change ROUNDS in tools/director.py")
    write_fm2(CUT, movie, c.rows)
    verify(movie, units, c.rows)
    EVENTS.write_text(json.dumps(dict(made_from=fingerprint(units, streams), seed=seed,
                                      mark=movie.mark, frames=len(c.rows), events=events,
                                      ram=bytes(c.nes.ram).hex()), indent=0))
    MOVIES.mkdir(exist_ok=True)
    for f in (CUT, LIVE, STREAMER):
        asm6502.save(MOVIES / f.name, f.read_bytes())
    rounds = sum(n.startswith("ROUND") for _, n, *_ in events)
    print(f"{CUT.name}: {movie.mark['battle'] + len(c.rows)} rows, {rounds} rounds, {events[-1][1]}, round trip ok")


if __name__ == "__main__":
    main()
