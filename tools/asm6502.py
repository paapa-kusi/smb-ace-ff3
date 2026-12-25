#!/usr/bin/env python3
"""A small deterministic 6502 assembler for this repo, using a subset of ca65 syntax.

Zero dependencies, so the payload builds on a bare Windows machine. The sources stay
valid ca65: with cc65 installed, `python tools/asm6502.py --crosscheck` also assembles
them with ca65/ld65 and fails unless both outputs are byte-for-byte identical.

Supported: labels, @cheap locals, `name = expr`, all official opcodes, automatic
zero-page selection, `<` `>` `+ - * / & | ^ << >>`, .include .incbin .byte .word .res
.charmap .org .assert. Symbols used as zero-page operands must be defined before use, as in ca65.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, BUILD = ROOT / "src", ROOT / "build"

PAYLOAD_ORG, PAYLOAD_MAX = 0x0300, 1280
SCREEN_MAX = 512  # the first overlay: two pages
LOADER_ORG, LOADER_LIMIT = 0x0080, 0x00C6

# file, address, size limit. The director's core also contains the block that its screen
# overlay carries (everything after CoreEnd), so it comes first.
UNITS = (
    ("ff3_boss", PAYLOAD_ORG, PAYLOAD_MAX),
    ("ff3_screen", PAYLOAD_ORG, SCREEN_MAX),
    ("stage1_loader", LOADER_ORG, LOADER_LIMIT - LOADER_ORG),
    ("ff3_director_core", PAYLOAD_ORG, PAYLOAD_MAX),
    ("ff3_director_screen", PAYLOAD_ORG, PAYLOAD_MAX),
)

# mode -> opcode, per mnemonic
_T = """
adc imm69 zp65 zpx75 abs6d absx7d absy79 indx61 indy71
and imm29 zp25 zpx35 abs2d absx3d absy39 indx21 indy31
asl acc0a zp06 zpx16 abs0e absx1e
bcc rel90
bcs relb0
beq relf0
bit zp24 abs2c
bmi rel30
bne reld0
bpl rel10
brk imp00
bvc rel50
bvs rel70
clc imp18
cld impd8
cli imp58
clv impb8
cmp immc9 zpc5 zpxd5 abscd absxdd absyd9 indxc1 indyd1
cpx imme0 zpe4 absec
cpy immc0 zpc4 abscc
dec zpc6 zpxd6 absce absxde
dex impca
dey imp88
eor imm49 zp45 zpx55 abs4d absx5d absy59 indx41 indy51
inc zpe6 zpxf6 absee absxfe
inx impe8
iny impc8
jmp abs4c ind6c
jsr abs20
lda imma9 zpa5 zpxb5 absad absxbd absyb9 indxa1 indyb1
ldx imma2 zpa6 zpyb6 absae absybe
ldy imma0 zpa4 zpxb4 absac absxbc
lsr acc4a zp46 zpx56 abs4e absx5e
nop impea
ora imm09 zp05 zpx15 abs0d absx1d absy19 indx01 indy11
pha imp48
php imp08
pla imp68
plp imp28
rol acc2a zp26 zpx36 abs2e absx3e
ror acc6a zp66 zpx76 abs6e absx7e
rti imp40
rts imp60
sbc imme9 zpe5 zpxf5 absed absxfd absyf9 indxe1 indyf1
sec imp38
sed impf8
sei imp78
sta zp85 zpx95 abs8d absx9d absy99 indx81 indy91
stx zp86 zpy96 abs8e
sty zp84 zpx94 abs8c
tax impaa
tay impa8
tsx impba
txa imp8a
txs imp9a
tya imp98
"""
OPS = {}
for _l in _T.strip().splitlines():
    _n, *_m = _l.split()
    OPS[_n] = {m[:-2]: int(m[-2:], 16) for m in _m}
SIZE = dict(imp=1, acc=1, imm=2, zp=2, zpx=2, zpy=2, indx=2, indy=2, rel=2, abs=3, absx=3, absy=3, ind=3)
WIDE = dict(zp="abs", zpx="absx", zpy="absy")

TOKEN = re.compile(
    r"\s*(?:(\$[0-9A-Fa-f]+)|(%[01]+)|(\d+)|('.')|(@?[A-Za-z_]\w*)|(<<|>>|[-+*/&|^<>()=]))"
)


class AsmError(Exception):
    pass


class Undefined(Exception):
    pass


class Assembler:
    def __init__(self, org: int, bins: dict | None = None):
        self.org, self.syms, self.charmap = org, {}, {}
        self.bins = bins or {}          # .incbin looks here before it looks into build/
        self.lines: list[tuple[str, str]] = []

    # ---- source -------------------------------------------------------------
    def read(self, path: Path) -> None:
        for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            text = self._strip(raw)
            m = re.match(r'\s*\.include\s+"([^"]+)"', text)
            if m:
                self.read(path.parent / m[1])
            elif text.strip():
                self.lines.append((f"{path.name}:{n}", text))

    @staticmethod
    def _strip(s: str) -> str:
        out, q = "", None
        for i, c in enumerate(s):
            if q:
                q = None if c == q else q
            elif c == '"' or (c == "'" and s[i + 2 : i + 3] == "'"):
                q = c
            elif c == ";":
                break
            out += c
        return out

    # ---- expressions ----------------------------------------------------------
    def _lookup(self, name: str) -> int:
        key = f"{self.scope}{name}" if name[0] == "@" else name
        if key not in self.syms:
            raise Undefined(name)
        if self.passno == 1 or key in self.seen or name in self.consts:
            return self.syms[key]
        self.forward = True
        return self.syms[key]

    def expr(self, text: str) -> int:
        toks, pos = [], 0
        text = text.strip()
        while pos < len(text):
            m = TOKEN.match(text, pos)
            if not m:
                raise AsmError(f"bad expression {text!r}")
            toks.append(m)
            pos = m.end()
        self._toks, self._i = toks, 0
        v = self._sum()
        if self._i != len(toks):
            raise AsmError(f"trailing tokens in {text!r}")
        return v

    def _peek(self):
        return self._toks[self._i][6] if self._i < len(self._toks) else None

    # ca65 precedence: unary, then * / & ^ << >>, then + - |, then comparison
    def _sum(self) -> int:
        v = self._term()
        while (o := self._peek()) in ("+", "-", "|"):
            self._i += 1
            r = self._term()
            v = v + r if o == "+" else v - r if o == "-" else v | r
        if self._peek() in ("=", "<", ">"):
            o = self._peek()
            self._i += 1
            eq = o == "<" and self._peek() == "="
            self._i += eq
            r = self._sum()
            v = int(v == r if o == "=" else v <= r if eq else v < r if o == "<" else v > r)
        return v

    def _term(self) -> int:
        v = self._unary()
        while (o := self._peek()) in ("*", "/", "&", "^", "<<", ">>"):
            self._i += 1
            r = self._unary()
            v = {"*": lambda: v * r, "/": lambda: v // r, "&": lambda: v & r,
                 "^": lambda: v ^ r, "<<": lambda: v << r, ">>": lambda: v >> r}[o]()
        return v

    def _unary(self) -> int:
        if self._i >= len(self._toks):
            raise AsmError("expression ends early")
        m = self._toks[self._i]
        self._i += 1
        if m[1]:
            return int(m[1][1:], 16)
        if m[2]:
            return int(m[2][1:], 2)
        if m[3]:
            return int(m[3])
        if m[4]:
            return self.charmap.get(ord(m[4][1]), ord(m[4][1]))
        if m[5]:
            return self._lookup(m[5])
        if m[6] == "(":
            v = self._sum()
            if self._peek() != ")":
                raise AsmError("missing )")
            self._i += 1
            return v
        if m[6] == "<":
            return self._unary() & 0xFF
        if m[6] == ">":
            return self._unary() >> 8 & 0xFF
        if m[6] == "-":
            return -self._unary()
        raise AsmError(f"unexpected {m[6]!r}")

    # ---- assembly ---------------------------------------------------------------
    def assemble(self) -> bytes:
        self.modes: dict[int, str] = {}
        self.consts: set[str] = set()
        for self.passno in (1, 2):
            self.pc, self.scope, self.seen, out = self.org, "", set(), bytearray()
            self.listing, self.errors, self.charmap = [], [], {}
            for i, (where, text) in enumerate(self.lines):
                try:
                    start, code = self.pc, self._line(i, text.strip())
                except (AsmError, Undefined) as e:
                    raise SystemExit(f"{where}: error: {type(e).__name__} {e}: {text.strip()}")
                out += code
                self.pc += len(code)
                self.listing.append((start, bytes(code), text))
        if self.errors:
            raise SystemExit("\n".join(self.errors + [f"({len(out)} bytes)"]))
        return bytes(out)

    def _define(self, name: str, value: int, const=False) -> None:
        key = f"{self.scope}{name}" if name[0] == "@" else name
        if self.passno == 1 and key in self.syms:
            raise AsmError(f"duplicate symbol {name}")
        if self.passno == 2 and self.syms[key] != value:
            raise AsmError(f"phase error on {name}")
        self.syms[key] = value
        self.seen.add(key)
        if const:
            self.consts.add(name)

    def _val(self, text: str) -> int:
        try:
            return self.expr(text)
        except Undefined:
            if self.passno == 2:
                raise
            return 0x100  # unknown on pass 1; resolved on pass 2

    def _byte(self, text: str, lo=-128) -> int:
        v = self._val(text)
        if self.passno == 2 and not lo <= v <= 255:
            raise AsmError(f"value {v} does not fit in a byte")
        return v & 0xFF

    def _line(self, idx: int, s: str) -> bytes:
        m = re.match(r"([A-Za-z_]\w*)\s*=\s*(.+)$", s)
        if m:
            self._define(m[1], self.expr(m[2]), const=True)
            return b""
        m = re.match(r"(@?[A-Za-z_]\w*):\s*", s)
        if m:
            if m[1][0] != "@":
                self.scope = m[1]
            self._define(m[1], self.pc)
            s = s[m.end() :]
            if not s:
                return b""
        word, _, rest = s.partition(" ")
        word, rest = word.lower(), rest.strip()
        if word[0] == ".":
            return self._directive(word, rest)
        if word not in OPS:
            raise AsmError("unknown instruction")
        return self._op(idx, OPS[word], rest)

    def _args(self, s: str) -> list[str]:
        return [a.strip() for a in re.findall(r"""(?:"[^"]*"|'.'|[^,])+""", s)]

    def _directive(self, d: str, rest: str) -> bytes:
        if d == ".byte":
            out = bytearray()
            for a in self._args(rest):
                if a[0] == '"':
                    out += bytes(self.charmap.get(ord(c), ord(c)) for c in a[1:-1])
                else:
                    out.append(self._byte(a))
            return bytes(out)
        if d == ".word":
            return b"".join((self._val(a) & 0xFFFF).to_bytes(2, "little") for a in self._args(rest))
        if d == ".res":
            a = self._args(rest)
            return bytes([self.expr(a[1]) if len(a) > 1 else 0]) * self.expr(a[0])
        if d == ".org":
            self.pc = self.expr(rest)
            return b""
        if d == ".incbin":
            name = rest.strip('"')
            return self.bins[name] if name in self.bins else (BUILD / name).read_bytes()
        if d == ".charmap":
            a, b = self._args(rest)
            self.charmap[ord(a[1])] = self.expr(b)  # the raw character, never remapped
            return b""
        if d == ".assert":
            a = self._args(rest)
            if self.passno == 2 and not self.expr(a[0]):
                raise AsmError(f"assertion failed: {a[-1]}")
            return b""
        raise AsmError("unknown directive")

    def _op(self, idx: int, modes: dict, rest: str) -> bytes:
        low = rest.lower().replace(" ", "")
        if not rest or low == "a":
            return bytes([modes["imp" if "imp" in modes else "acc"]])
        if rest[0] == "#":
            return bytes([modes["imm"], self._byte(rest[1:])])
        if "rel" in modes:
            d = self._val(rest) - (self.pc + 2)
            if self.passno == 2 and not -128 <= d <= 127:
                self.errors.append(f"{self.lines[idx][0]}: error: branch out of range ({d}): {rest}")
            return bytes([modes["rel"], d & 0xFF])
        if low[0] == "(" and (low.endswith(",x)") or low.endswith("),y")):
            mode = "indx" if low.endswith("x)") else "indy"
            return bytes([modes[mode], self._byte(rest[1:].rsplit("," if mode == "indx" else ")", 1)[0], 0)])
        if low[0] == "(" and low[-1] == ")" and "ind" in modes:
            return bytes([modes["ind"]]) + (self._val(rest[1:-1]) & 0xFFFF).to_bytes(2, "little")
        sfx = low[-1] if low[-2:] in (",x", ",y") else ""
        body = rest.rsplit(",", 1)[0] if sfx else rest
        self.forward = False
        v = self._val(body)
        mode = "zp" + sfx
        if self.passno == 1:
            if not (0 <= v < 0x100 and mode in modes):
                mode = "abs" + sfx
            self.modes[idx] = mode
        mode = self.modes[idx]
        if mode not in modes:
            raise AsmError(f"addressing mode {mode} not available")
        n = SIZE[mode] - 1
        if self.passno == 2 and not 0 <= v < 1 << 8 * n:
            raise AsmError(f"operand {v:#x} out of range")
        return bytes([modes[mode]]) + (v & 0xFFFF).to_bytes(2, "little")[:n]


def assemble_file(path: Path, org: int, bins: dict | None = None) -> tuple[bytes, dict, list]:
    a = Assembler(org, bins)
    a.read(Path(path))
    return a.assemble(), dict(a.syms), a.listing


# ---- products -----------------------------------------------------------------
def save(path: Path, data: bytes) -> None:
    """Write, unless the file already says the same: tools that run side by side stay out of each other's way."""
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def build(verbose=True) -> dict:
    """Assemble every stage into build/. Any size over its limit stops the build."""
    BUILD.mkdir(exist_ok=True)
    out, bins = {}, {}
    for name, org, limit in UNITS:
        code, sym, lst = assemble_file(SRC / f"{name}.asm", org, bins)
        if "SideEnd" in sym:
            size = sym["CoreEnd"] - org
            cut = size + sym["SideEnd"] - sym["STABLES"]
            code, side, zcode = code[:size], code[size:cut], code[cut:]
            bins = {"ff3_director_side.bin": side, "ff3_director_zcode.bin": zcode.ljust(16, b"\0")}
            for file, data in bins.items():
                save(BUILD / file, data)
            out["ff3_director_side"] = dict(code=side, sym=sym, org=sym["STABLES"])
        if len(code) > limit:
            raise SystemExit(f"FAIL: {name}.bin is {len(code)} bytes, limit {limit}")
        save(BUILD / f"{name}.bin", code)
        listing = "".join(f"{pc:04X}  {b[:8].hex(' '):<24}{text}\n" for pc, b, text in lst)
        save(BUILD / f"{name}.lst", listing.encode())
        if verbose:
            print(f"{name + '.bin':<18} {len(code):5} / {limit:4} bytes  ${org:04X}-${org + len(code) - 1:04X}")
        out[name] = dict(code=code, sym=sym, org=org)
    save(BUILD / "memory_report.txt", report(out).encode())
    return out


def report(units: dict) -> str:
    L = ["NES CPU RAM: 2,048 bytes ($0000-$07FF)", ""]
    boss = units["ff3_boss"]
    size = len(boss["code"])
    load = units["stage1_loader"]
    L += [
        "  $0000-$007F  battle engine state",
        f"  ${load['org']:04X}-${load['org'] + len(load['code']) - 1:04X}  stage 1 loader ({len(load['code'])} bytes), $00C6-$00C9 its variables",
        "  $0100-$01FF  hardware stack",
        "  $0200-$02FF  OAM shadow",
        f"  $0300-${0x2FF + size:04X}  ff3_boss.bin: {size} bytes, {PAYLOAD_MAX - size} free of {PAYLOAD_MAX}",
        f"  $0300-${0x2FF + len(units['ff3_screen']['code']):04X}  ff3_screen.bin: {len(units['ff3_screen']['code'])} bytes, runs first and is overwritten",
    ]
    for name in ("ff3_boss", "ff3_screen"):
        u = units[name]
        end = u["org"] + len(u["code"])
        lab = sorted((v, k) for k, v in u["sym"].items()
                     if "@" not in k and u["org"] <= v < end and re.match(r"[A-Zs][a-z]", k + "x"))
        lab = [x for x in lab if not re.match(r"s[A-Z]", x[1])]
        L += ["", f"{name}.bin"]
        L += [f"  ${a:04X}  {e - a:4}  {n}" for (a, n), e in zip(lab, [a for a, _ in lab[1:]] + [end]) if e > a]
    L += ["", "Zero page"]
    L += [f"  ${v:02X}  {k[3:]}" for v, k in sorted((v, k) for k, v in boss["sym"].items() if k.startswith("zp_"))]
    return "\n".join(L) + "\n"


def crosscheck() -> bool:
    """Assemble the same sources with real ca65/ld65 and compare bytes."""
    exe = shutil.which("ca65")
    local = ROOT / ".tools" / "cc65" / "bin" / "ca65.exe"
    if not exe and local.exists():
        exe = str(local)
    if not exe:
        print("crosscheck: ca65 not found, skipped")
        return True
    ld = str(Path(exe).with_name(Path(exe).name.replace("ca65", "ld65")))
    ok = True
    for name, org, _ in UNITS:
        obj, out = BUILD / f"{name}.o", BUILD / f"{name}.ca65.bin"
        cfg = BUILD / f"{name}.cfg"
        cfg.write_text(f"MEMORY {{ M: start=${org:04X}, size=$0800, file=%O; }}\nSEGMENTS {{ CODE: load=M, type=rw; }}\n")
        subprocess.run([exe, "-I", str(SRC), "--bin-include-dir", str(BUILD), "-o", str(obj), str(SRC / f"{name}.asm")], check=True)
        subprocess.run([ld, "-C", str(cfg), "-o", str(out), str(obj)], check=True)
        ours = (BUILD / f"{name}.bin").read_bytes()
        if name == "ff3_director_core":
            ours += (BUILD / "ff3_director_side.bin").read_bytes()
            ours += (BUILD / "ff3_director_zcode.bin").read_bytes()[: out.stat().st_size - len(ours)]
        same = out.read_bytes() == ours
        ok &= same
        print(f"crosscheck {name}: {'identical to ca65' if same else 'DIFFERS from ca65'}")
    return ok


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Assemble the payload and the loader into build/")
    p.add_argument("--crosscheck", action="store_true", help="compare against real ca65/ld65")
    a = p.parse_args()
    build()
    if a.crosscheck and not crosscheck():
        sys.exit(1)
