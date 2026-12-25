#!/usr/bin/env python3
"""Turn the assembled stages into controller input and append it to a World 1-2 ACE movie.

    prefix (rows 0-3449)   ratnes' run: power-on to the ACE in World 1-2
    stage 0                one instruction per frame, typed on both controllers, writes the
                           loader into zero page and jumps to it
    stage 1, overlay 1     256 frames, 2 bytes each: ff3_screen.bin
    gap                    the overlay paints the battle screen
    stage 1, overlay 2     640 frames, 2 bytes each: ff3_boss.bin
    end                    nothing held: controller 1 now plays the battle

The Director's Cut has the same stages with its own overlays; see tools/director.py.

How stage 0 works. The prefix leaves OperMode_Task ($0772) at 6, one past the end of the
game's jump table. Every NMI the game reads both controllers into $06FC/$06FD and then jumps
to $06FC. Controller 1 is the opcode, controller 2 the low operand byte, and the zero that
SMB1 keeps in $06FE the high one: `STA $0080` is A+Up+Down+Right on 1 and A on 2. The bytes that
follow are harmless and end in an RTS, so the game comes back next frame for another one.
A, X and Y are always $06, $FF and $0E there, so STA/STX/STY give three starting values and
INC/DEC/ASL/LSR make the rest.

The game drops Start and Select while they are held for a second frame, which would change
the instruction, so the plan never needs either button twice in a row on one controller.
"""
from __future__ import annotations

import argparse
import collections
import zipfile
from pathlib import Path

import asm6502

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
PREFIX = ROOT / "third_party" / "ratnes" / "mario-3416.fm2"
HANDOFF_ROW = 3450      # first row of the prefix that types an instruction of its own
BUTTONS = "RLDUTSBA"    # FM2 column order; column i is bit i of the byte the game sees
START_SELECT = 0x30
OPCODE = dict(STA=0x8D, STX=0x8E, STY=0x8C, INC=0xEE, DEC=0xCE, ASL=0x0E, LSR=0x4E, JMP=0x4C)
REGS = dict(STA=0x06, STX=0xFF, STY=0x0E)
UNARY = {
    "INC": lambda v: (v + 1) & 0xFF,
    "DEC": lambda v: (v - 1) & 0xFF,
    "ASL": lambda v: (v << 1) & 0xFF,
    "LSR": lambda v: v >> 1,
}
IDLE = ("ASL", 0x00)    # the junk after $06FC shifts $0000 every frame anyway
PAINT_ROWS = 0          # ff3_screen finishes before the next sprite-0 hit; see tests
CLASSIC = ("ff3_screen", "ff3_boss", PAINT_ROWS)
DIRECTOR = ("ff3_director_screen", "ff3_director_core", 1)      # overlay, engine, paint rows


# ---- stage 0 --------------------------------------------------------------------------------
def recipes() -> dict[int, tuple[str, ...]]:
    """Shortest instruction sequence that leaves each value in a cell of unknown contents."""
    best = {v: (op,) for op, v in REGS.items()}
    todo = collections.deque(best)
    while todo:
        v = todo.popleft()
        for op, f in UNARY.items():
            if f(v) not in best:
                best[f(v)] = best[v] + (op,)
                todo.append(f(v))
    return best


def plan_stage0(cells: dict[int, int], entry: int) -> list[tuple[str, int]]:
    """Order the instructions so neither controller repeats Start or Select."""
    rec = recipes()
    left = {a: collections.deque(rec[v]) for a, v in cells.items()}
    out, held = [], (START_SELECT, START_SELECT)  # assume the worst about the prefix
    while left:
        ok = [a for a, q in left.items()
              if not (OPCODE[q[0]] & held[0] & START_SELECT or a & held[1] & START_SELECT)]
        if ok:
            # Cells whose address needs both buttons can only follow one that needs none.
            share = collections.Counter()
            for a, q in left.items():
                share[a & START_SELECT] += len(q)
            a = max(ok, key=lambda a: (share[a & START_SELECT], len(left[a]), -a))
            op = (left[a].popleft(), a)
            if not left[a]:
                del left[a]
        else:
            op = IDLE
        out.append(op)
        held = OPCODE[op[0]], op[1]
    if entry & held[1] & START_SELECT:
        out.append(IDLE)
    return out + [("JMP", entry)]


def stage0_rows(plan) -> list[tuple[int, int]]:
    return [(OPCODE[op], a) for op, a in plan]


# ---- movie ----------------------------------------------------------------------------------
def pads_to_fm2(*pads: int) -> str:
    """Two controllers, or four for a movie with a Four Score."""
    return "|0|" + "".join("".join(c if v >> i & 1 else "." for i, c in enumerate(BUTTONS)) + "|" for v in pads) + "|"


def fm2_to_pads(line: str) -> tuple[int, ...]:
    """Two controllers, or all four of a Four Score movie."""
    parts = line.split("|")[2:]
    f = lambda s: sum(1 << i for i, c in enumerate(s[:8]) if c not in " .")
    return tuple(map(f, parts[: 4 if len(parts) > 5 else 2]))


def read_fm2(path: Path) -> tuple[list[str], list[str]]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [l for l in lines if l and l[0] != "|"], [l for l in lines if l[:1] == "|"]


def read_bk2(path: Path) -> list[str]:
    """BizHawk movie -> FM2 rows. The column order comes from the file's own LogKey line."""
    with zipfile.ZipFile(path) as z:
        log = z.read("Input Log.txt").decode("utf-8-sig").splitlines()
    key = next((l for l in log if l.startswith("LogKey:")), None)
    if not key:
        raise SystemExit(f"{path}: no LogKey line")
    cols = [c for c in key[7:].replace("#", "|").split("|") if c]
    bit = {n: i for i, n in enumerate(("Right", "Left", "Down", "Up", "Start", "Select", "B", "A"))}
    rows = []
    for l in log:
        if l[:1] != "|":
            continue
        marks, pads = l.replace("|", ""), [0, 0]
        if len(marks) != len(cols):
            raise SystemExit(f"{path}: input row does not match its LogKey")
        for name, m in zip(cols, marks):
            who, _, button = name.partition(" ")
            if m != "." and who in ("P1", "P2") and button in bit:
                pads[who == "P2"] |= 1 << bit[button]
        rows.append(pads_to_fm2(*pads))
    return rows


def read_movie(path: Path) -> tuple[list[str], list[str]]:
    """FM2 header and rows of an .fm2 or .bk2 movie. A .bk2 borrows the bundled movie's header."""
    if Path(path).suffix.lower() == ".bk2":
        return read_fm2(PREFIX)[0], read_bk2(path)
    return read_fm2(path)


def stream(data: bytes, pages: int) -> list[tuple[int, int]]:
    data = data.ljust(pages * 256, b"\0")
    assert len(data) == pages * 256
    return [(data[i], data[i + 1]) for i in range(0, len(data), 2)]


class Movie:
    """All rows plus the row number at which each part starts."""

    def __init__(self, units: dict, prefix: Path = PREFIX, handoff: int = HANDOFF_ROW, kind=CLASSIC):
        self.header, rows = read_movie(prefix)
        self.handoff = handoff
        if len(rows) < handoff:
            raise SystemExit(f"{prefix}: only {len(rows)} rows, need {handoff}")
        self.kind = screen, engine, paint = kind
        pages = -(-len(units[screen]["code"]) // 256)
        loader = units["stage1_loader"]
        cells = {loader["org"] + i: b for i, b in enumerate(loader["code"])}
        cells[loader["sym"]["load_end"]] = 3 + pages
        self.plan = plan_stage0(cells, loader["org"])
        self.cells = cells
        parts = [
            ("stage0", stage0_rows(self.plan)),
            ("overlay1", stream(units[screen]["code"], pages)),
            ("paint", [(0, 0)] * paint),
            ("overlay2", stream(units[engine]["code"], 5)),
        ]
        self.prefix_rows = rows[:handoff]
        self.mark, self.pads = {}, []
        for name, p in parts:
            self.mark[name] = handoff + len(self.pads)
            self.pads += p
        self.mark["battle"] = handoff + len(self.pads)

    def lines(self, extra=()) -> list[str]:
        return self.prefix_rows + [pads_to_fm2(*p) for p in self.pads] + [pads_to_fm2(p, 0) for p in extra]

    def write_fm2(self, path: Path, extra=()) -> None:
        head = [h for h in self.header if not h.startswith("comment")]
        head += [
            "comment author ratnes (World 1-2 ACE, rows 0-3449); smb1-ace-ff3 (rows 3450 on)",
            *(f"comment row {r} {n}" for n, r in self.mark.items()),
        ]
        Path(path).write_text("\n".join(head + self.lines(extra)) + "\n", encoding="utf-8", newline="\n")


# ---- round trip -----------------------------------------------------------------------------
def replay(rows: list[tuple[int, int]], mark: dict, handoff: int) -> dict:
    """Decode the finished movie the way the console does and return what lands in RAM.

    Independent of the planner: applies SMB1's Start/Select filter, executes the typed
    instructions, and collects the two streams.
    """
    ram, held = {}, [START_SELECT, START_SELECT]
    names = {v: k for k, v in OPCODE.items()}
    row = handoff
    while True:
        seen = []
        for i, v in enumerate(rows[row]):
            if v & held[i] & START_SELECT:
                v &= ~START_SELECT & 0xFF
            else:
                held[i] = v
            seen.append(v)
        row += 1
        op, a = names[seen[0]], seen[1]
        if op == "JMP":
            entry = a
            break
        ram[a] = REGS[op] if op in REGS else UNARY[op](ram.get(a, 0))
    take = lambda n: bytes(b for p in rows[row : row + n] for b in p)
    first = take(mark["paint"] - row)
    row = mark["overlay2"]
    second = take(640)
    return dict(ram=ram, entry=entry, overlay1=first, overlay2=second)


def verify(path: Path, movie: Movie, units: dict) -> list[str]:
    _, rows = read_fm2(path)
    got = replay([fm2_to_pads(r)[:2] for r in rows], movie.mark, movie.handoff)
    screen, engine, _ = movie.kind
    first, second = units[screen]["code"], units[engine]["code"]
    checks = {
        "loader": all(got["ram"].get(a) == v for a, v in movie.cells.items()) and got["entry"] == 0x80,
        f"{screen}.bin": got["overlay1"][: len(first)] == first,
        f"{engine}.bin": got["overlay2"][: len(second)] == second,
        "prefix": [fm2_to_pads(r)[:2] for r in rows[: movie.handoff]] == [fm2_to_pads(r) for r in movie.prefix_rows],
    }
    bad = [k for k, ok in checks.items() if not ok]
    if bad:
        raise SystemExit(f"round trip FAILED: {', '.join(bad)}")
    return list(checks)


def write_lua(path: Path, movie: Movie) -> Path:
    """verify_in_smb1.lua with the rows inside it, so the emulator needs no file access."""
    src = Path(__file__).with_name("verify_in_smb1.lua").read_text(encoding="utf-8")
    data = "".join("%02x%02x" % fm2_to_pads(l) for l in movie.lines())
    text = "\n".join(data[i : i + 96] for i in range(0, len(data), 96))
    out = src.replace("local EMBEDDED = nil", f"local EMBEDDED = [[\n{text}]]", 1)
    out = out.replace("local BATTLE = 4789", f"local BATTLE = {movie.mark['battle']}", 1)
    assert out.count("local EMBEDDED = [[") == 1
    path.write_text(out, encoding="utf-8", newline="\n")
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--prefix", type=Path, default=PREFIX, help="ACE movie (.fm2 or .bk2) to build on")
    p.add_argument("--handoff", type=int, default=HANDOFF_ROW,
                   help="first row that types our own instructions; depends on the prefix")
    p.add_argument("--out", type=Path, default=BUILD / "smb1_ace_ff3_boss.fm2")
    a = p.parse_args()
    units = asm6502.build()
    m = Movie(units, a.prefix, a.handoff)
    m.write_fm2(a.out)
    ok = verify(a.out, m, units)
    lua = write_lua(a.out.with_suffix(".lua"), m)
    print(f"stage 0: {len(m.plan)} instructions for {len(m.cells)} bytes")
    print("rows: " + ", ".join(f"{n} {r}" for n, r in m.mark.items()))
    print(f"{a.out.name}: {m.mark['battle']} rows, round trip ok ({', '.join(ok)})")
    print(f"{lua.name}: the same rows inside verify_in_smb1.lua, for emulators that block file access")


if __name__ == "__main__":
    main()
