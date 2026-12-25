#!/usr/bin/env python3
"""Compile the choreography in tools/choreography.py into controller-port-2 streams.

    build/streams.bin      every stream, for the live streamer (format below)
    build/streams.txt      length, start-up delay and buffer use of each one

The core asks for a stream by number (zp_req). The answer goes to $4017, two bytes per frame:

    preroll, number        the header; the core then waits `preroll` frames
    packet data ...        fills a 96-byte ring while packets are taken out of it

A movie can only change a controller once per frame, so two bytes per frame (controllers 2 and
4 on a Four Score) is all there is, for the live streamer too. The compiler therefore works like
a video encoder: it finds the shortest preroll with which no packet is ever late, and stuffs
idle frames with do-nothing writes when the ring would overflow.

Packets:  01 hi lo len tile...            background tiles; hi bit 6 = downwards
          02 first count (y tile attr x)  sprites
          03 number c0 c1 c2 c3           palette
          04 x y noise                    shake the screen; noise 0 = no sound
          05 register value               $4000-$400F
          06 first count v...             sprite velocity, (dy+8)*16 + dx+8; 0 = stop
          07                              cue: the blow lands, the core shows the number
          80+n                            end of frame, then n idle frames (00 = none)
          FF                              end of stream
          len/count bit 7: one value for the whole run

streams.bin: "CoD2", number of streams, then per stream: number, length (2 bytes, low first),
data. The data includes the header.
"""
from __future__ import annotations

import collections

import asm6502

RING = 96
NOP = bytes([5, 13, 0])         # $400D is not connected to anything
CYCLES = 1500                   # for one frame's packet, in vblank after DMA and status line
FX, CURSOR = 0, 17
HEROES = ((18, 8), (26, 8), (34, 6), (40, 6))
HEAD, CHAIN = (46, 52), (50, 56)
LADY = 58
OFF = 0xF0
FLIP, VFLIP = 0x40, 0x80
CHARS = {c: i for i, c in enumerate("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ ")} | {"-": 0x28, "!": 0x2B}


def _objects():
    """Where ff3_director_screen.asm puts everything: 64 x (y, tile, attr, x)."""
    oam = [(OFF, OFF, OFF, OFF)] * 17
    for x, y, tile, attr, parts in (
        (16, OFF, 0x63, 3, 1), (176, 40, 0x00, FLIP, 8), (194, 72, 0x00, FLIP, 8),
        (180, 104, 0xCD, 5, 6), (198, 128, 0xCD, 5, 6), (120, 56, 0xBE, 2, 4), (104, 56, 0x64, 2, 2),
        (120, 119, 0xBE, 2, 4), (104, 119, 0x64, 2, 2), (56, 76, 0x7A, 2 | FLIP, 2),
        (56, 84, 0xDA, 2 | FLIP, 2), (56, 92, 0xD8, 6, 2)):
        for p in range(parts):
            t, a = (tile + p // 2, attr & ~4 | (p & 1) * FLIP) if attr & 4 else (tile + (p ^ 1), attr)
            oam.append((y + p // 2 * 8, t, a, x + p % 2 * 8))
    return oam


HOME = _objects()


def nib(dx, dy):
    if not (-7 <= dx <= 7 and -7 <= dy <= 7):
        raise ValueError(f"velocity {dx},{dy} is out of range")
    return 0 if dx == dy == 0 else (dy + 8) << 4 | dx + 8


class Stream:
    """One animation. `t` is the frame that the next call writes to; methods marked with
    `frames` advance it. Set `t` to work on something else at the same time."""

    def __init__(self, name):
        self.name, self.t = name, 0
        self.at = collections.defaultdict(list)     # frame -> packets
        self.end = 0
        self.tight = set()      # frames before which the compiler must not wait

    # ---- packets
    def put(self, *data):
        count = {1: 3, 2: 2, 6: 2}.get(data[0])
        if count and not data[count] & 0x7F:
            raise ValueError(f"{self.name}: a packet without content would run for 256 bytes")
        self.at[self.t].append(bytes(data))
        self.end = max(self.end, self.t)
        return self

    def wait(self, n):
        self.t += n
        self.end = max(self.end, self.t)
        return self

    def tiles(self, row, col, tiles, down=False):
        a = 0x2000 + row * 32 + col
        return self.put(1, a >> 8 | (0x40 if down else 0), a & 255, len(tiles), *tiles)

    def run(self, row, col, n, tile, down=False):
        a = 0x2000 + row * 32 + col
        return self.put(1, a >> 8 | (0x40 if down else 0), a & 255, 0x80 | n, tile)

    def text(self, s, row=2, col=2, width=17):
        """Write s and blank the rest of its field."""
        if len(s) > width:
            raise ValueError(f"{s!r} is longer than {width}")
        lead = len(s) - len(s.lstrip())
        if lead > 3:
            self.run(row, col, lead, 0x24)
        else:
            lead = 0
        if s:
            self.tiles(row, col + lead, [CHARS[c] for c in s[lead:]])
        if len(s) < width:
            self.run(row, col + len(s), width - len(s), 0x24)
        return self

    def banner(self, s):
        """A long line across the arena's floor; banner('') removes it."""
        if s:
            return self.tiles(18, 1, [CHARS[c] for c in s])
        return self.run(18, 1, 24, 0x24)

    def pal(self, n, *colors):
        return self.put(3, n, 0x0F, *colors)

    def spr(self, first, sprites):
        """sprites: (y, tile, attr, x), as in OAM."""
        return self.put(2, first, len(sprites), *(v & 255 for s in sprites for v in s))

    def copies(self, first, n, y, tile, attr, x):
        return self.put(2, first, 0x80 | n, y & 255, tile, attr, x & 255)

    def hide(self, first, n):
        return self.copies(first, n, OFF, 0xFC, 0, 0)

    def vel(self, first, n, dx=0, dy=0):
        return self.put(6, first, 0x80 | n, nib(dx, dy))

    def vels(self, first, vs):
        if len(set(vs)) == 1:
            return self.vel(first, len(vs), *vs[0])
        return self.put(6, first, len(vs), *(nib(*v) for v in vs))

    def shake(self, x, y=0, noise=0):
        return self.put(4, x, y, noise)

    def sound(self, reg, val):
        return self.put(5, reg, val)

    def cue(self):
        return self.put(7)

    def keep(self, since):
        """Everything from frame `since` until now belongs together: no waiting inside."""
        self.tight |= set(range(since + 1, self.t + 1))
        return self

    # ---- moves
    def move(self, first, n, dx, dy, frames):
        """Move n sprites by exactly (dx, dy) in `frames` frames, then stop them. The faster
        pixels of an uneven distance come first, so there are at most three velocities."""
        def step(d, f):
            q, rest = divmod(abs(d), frames)
            return (q + (f < rest)) * (1 if d > 0 else -1)
        last = None
        for f in range(frames):
            v = step(dx, f), step(dy, f)
            if v != last:
                self.vel(first, n, *v)
                last = v
            self.wait(1)
        return self.vel(first, n)

    def paths(self, first, start, where, frames, every=4, stop=True):
        """Steer sprites from `start` [(x, y)] along where(i, 0..1) with a new velocity each
        `every` frames. Rounding errors do not add up. Returns the final positions."""
        pos = [list(p) for p in start]
        for f in range(0, frames, every):
            k = min(every, frames - f)
            vs = []
            for i, p in enumerate(pos):
                x, y = where(i, (f + k) / frames)
                v = [max(-7, min(7, round((q - c) / k))) for q, c in zip((x, y), p)]
                p[0] += v[0] * k
                p[1] += v[1] * k
                vs.append(tuple(v))
            self.vels(first, vs)
            self.wait(k)
        if stop:
            self.vel(first, len(pos))
        return pos

    # ---- output
    def frames(self):
        """Packets per frame. Tiles, colours and sounds that do not fit into a frame's vblank
        slip to the next one; anything that moves stays where it was put."""
        out, late, t = [], [], 0
        while t <= self.end or late:
            ops, late, now = late + self.at.get(t, []), [], []
            for op in ops:
                fixed = op[0] in (2, 4, 6)
                rest = [o for o in ops[len(now) + len(late) + 1 :] if o[0] in (2, 4, 6)]
                if not fixed and (late or cost(now + [op] + rest) > CYCLES):
                    late.append(op)
                else:
                    now.append(op)
            out.append(now)
            t += 1
        return out

    def compile(self, number):
        """-> (bytes with header, info)"""
        frames = self.frames()
        for t, ops in enumerate(frames):
            if (c := cost(ops)) > CYCLES:
                raise SystemExit(f"{self.name}: frame {t} needs {c} cycles of vblank, limit {CYCLES}")
        data, preroll, held, peak, stuffed = encode(frames, self.name, self.tight)
        return bytes([preroll, number]) + data, dict(name=self.name, bytes=len(data), preroll=preroll, held=held,
                                                     frames=len(frames) + held, peak=peak, stuffed=stuffed)


def cost(ops):
    """CPU cycles of a frame's packet, rounded up. The strict 6502 in the tests has the last word."""
    c = 80
    for op in ops:
        k, n = op[0], len(op)
        run = {1: 3, 2: 2, 6: 2}.get(k)
        c += 36 + 48 * n
        if run is not None and op[run] & 0x80:
            c += (op[run] & 0x7F) * {1: 17, 2: 76, 6: 34}[k]
        elif k == 6:
            c += 14 * (n - 3)
    return c


def still(frames):
    """Per frame: is every sprite at rest when it begins?"""
    out, moving = [], set()
    for ops in frames:
        out.append(not moving)
        for op in ops:
            if op[0] == 6:
                for i in range(op[2] & 0x7F):
                    (moving.add if op[3 if op[2] & 0x80 else 3 + i] else moving.discard)(op[1] + i)
    return out


def encode(frames, name, tight=()):
    """-> (bytes, preroll, frames of waiting put in, fullest ring, NOPs).

    Starts with no waiting at all. Whenever a packet would arrive late, wait one frame longer
    at the last moment before it at which nothing moves, or else before the first packet."""
    frames, preroll, held = [list(f) for f in frames], 1, 0
    loose = [t not in tight for t in range(len(frames))]
    while True:
        out, late, peak, stuffed = _encode(frames, preroll)
        if late is None:
            return out, preroll, held, peak, stuffed
        rest = still(frames)
        at = next((t for t in range(late, 0, -1) if rest[t] and loose[t]), 0)
        if at:
            frames.insert(at, [])
            loose.insert(at, True)
            held += 1
        else:
            preroll += 1
        if preroll > RING // 2 or held > 400:
            raise SystemExit(f"{name}: frame {late - held} has too much data for the motion before it")


def _encode(frames, preroll):
    """-> (bytes, first late frame or None, fullest ring, NOPs)

    The core stores two bytes in every frame of a stream, even when the streamer has nothing
    left to send, so a long quiet end has to be stuffed as well."""
    out, peak, stuffed, t = bytearray(), 2 * preroll, 0, 0
    arrived = lambda t: 2 * (preroll + t)
    while t < len(frames):
        out += b"".join(frames[t])
        last, idle = t == len(frames) - 1, 0
        if not last:
            while t + 2 + idle < len(frames) and not frames[t + 1 + idle] and idle < 126:
                idle += 1
            # What arrives before the next packet must fit in the ring.
            over = lambda i: arrived(t + 1 + i) - (len(out) + 1) - RING
            while idle and over(idle) > 0:
                idle -= 1
            while over(idle) > 0:
                out += NOP
                stuffed += 1
        out.append(0xFF if last else 0x80 | idle if idle else 0)
        if len(out) > arrived(t):
            return out, t, peak, stuffed
        if not last:
            peak = max(peak, arrived(t + 1 + idle) - len(out))
        t += 1 + idle
    if len(out) & 1:
        out.append(0)
    return bytes(out), None, peak, stuffed


def build(verbose=True) -> dict[int, bytes]:
    import choreography
    out, lines = {}, []
    for number, s in sorted(choreography.streams().items()):
        out[number], i = s.compile(number)
        lines.append(f"${number:02X}  {i['name']:<14} {i['bytes']:4} bytes  {i['preroll']:3} + {i['frames']:3} frames ({i['held']:2} waiting)"
                     f"  ring {i['peak']:3}/{RING}  {i['stuffed']:3} stuffed")
    blob = b"CoD2" + bytes([len(out)])
    for n, d in out.items():
        blob += bytes([n, len(d) & 255, len(d) >> 8]) + d
    asm6502.BUILD.mkdir(exist_ok=True)
    asm6502.save(asm6502.BUILD / "streams.bin", blob)
    asm6502.save(asm6502.BUILD / "streams.txt", ("\n".join(lines) + "\n").encode())
    if verbose:
        print(f"streams.bin: {len(out)} streams, {len(blob)} bytes, at most 2 bytes per frame on $4017")
    return out


def read_bin(blob: bytes) -> dict[int, bytes]:
    if blob[:4] != b"CoD2":
        raise SystemExit("not a streams.bin")
    out, at = {}, 5
    for _ in range(blob[4]):
        n = blob[at + 1] | blob[at + 2] << 8
        out[blob[at]] = blob[at + 3 : at + 3 + n]
        at += 3 + n
    return out


class Streamer:
    """The other end of the handshake, frame by frame. tools/pad2_streamer.lua does the same."""

    def __init__(self, streams):
        self.streams, self.data, self.at = streams, b"", 0
        self.tick, self.pair = None, (0, 0)
        self.log = []

    def __call__(self, frame, tick, req, on) -> tuple[int, int]:
        """zp_frame, zp_req and zp_on as they are when the frame starts -> controllers 2 and 4."""
        if tick != self.tick:               # else the engine missed a vblank and has not read the last pair
            self.tick, self.pair = tick, self._next(frame, req, on)
        return self.pair

    def _next(self, frame, req, on):
        if self.at >= len(self.data) and req and not on:
            self.data, self.at = self.streams[req], 0
            self.log.append((frame, req))
        if self.at >= len(self.data):
            return 0, 0
        pair = self.data[self.at], self.data[self.at + 1]
        self.at += 2
        return pair


if __name__ == "__main__":
    build()
    print((asm6502.BUILD / "streams.txt").read_text(), end="")
