"""Shows what is on the controllers: a panel beside the picture, and a map of the whole movie.

Every lit cell is a button that the movie holds in that frame, nothing is made up for looks. One
row of the panel is one frame, the newest on top. The letters come from the SMB1 dump that the
capture runs on anyway, so there is no font (and no ROM data) in this repository.
"""
from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
from PIL import Image

import compile_streams

PADS = ((0, "PAD 1", (244, 150, 58)), (1, "PAD 2", (78, 160, 250)), (3, "PAD 4", (186, 108, 246)))
WHITE, GREY, DARK = (252, 252, 252), (124, 124, 124), (17, 17, 20)
WIDTH, HEIGHT = 288, 480                # next to a picture of 512 x 480
CELL, PAD_W, PAD_GAP = 10, 80, 12       # one button, one controller
TOP, ROLL = 88, 248                     # the scrolling part; two pixels per frame
X = [12 + k * (PAD_W + PAD_GAP) for k in range(3)]
SHORT = {"OUT": "STEP", "BACK": "STEP", "MENU": "MENU", "ROUND": "NEW ROUND", "CHEER": "VICTORY",
         "BREAK": "BARRIER BROKEN", "CHARGE": "CHARGING", "DEATH": "BOSS DEATH"}


def caption(name):
    """A stream's name for people. Trailing digits say which phase it is made for."""
    kind = name.split()[0]
    return SHORT.get(kind) or (name if kind == "PHASE" else name.rstrip(" 0123456789") if name[-2:-1] == " " else name)


class Display:
    """rows: four controllers per frame. mark, events: as in build/director_cut.json."""

    def __init__(self, rows, mark, events, streams, names, chr_rom):
        self.rows, self.mark = np.array(rows, np.uint8), mark
        self.font = np.unpackbits(np.frombuffer(chr_rom[0x1000:0x2000], np.uint8)).reshape(256, 2, 8, 8).any(1)
        n, number = len(rows), {v: k for k, v in names.items()}
        self.active, self.saying = np.zeros(n, bool), [""] * n
        self.active[mark["stage0"] : mark["battle"]] = True
        self.active[mark["paint"] : mark["overlay2"]] = False       # the painter at work, nobody types
        for row, name, *_ in events:
            end = min(n, row + len(streams[number[name]]) // 2)
            self.active[row:end] = True
            self.saying[row:end] = [name] * (end - row)
        self.events = events
        self.bytes = 2 * np.cumsum(self.active)                     # each of these frames carries two
        bits = np.unpackbits(self.rows, axis=1).reshape(n, 4, 8).astype(bool)      # A B S T U D L R
        self.bits = bits
        roll = np.zeros((n, WIDTH, 3), np.uint8)
        for (pad, _, color), x in zip(PADS, X):
            for b in range(8):
                roll[:, x + b * CELL : x + (b + 1) * CELL - 1] = np.where(bits[:, pad, b, None, None], color, DARK)
        self.roll = np.concatenate([roll[::-1], np.zeros((ROLL // 2, WIDTH, 3), np.uint8)])

    # ---- text
    def write(self, img, x, y, text, color, size=1, pitch=8):
        """x None: centred."""
        x = (img.shape[1] - (len(text) - 1) * pitch * size - 8 * size) // 2 if x is None else x
        for i, c in enumerate(text):
            glyph = self.font[compile_streams.CHARS[c]].repeat(size, 0).repeat(size, 1)
            at = x + i * pitch * size
            img[y : y + 8 * size, at : at + 8 * size][glyph] = color

    def stage(self, row):
        """-> (what each controller is right now, what is being sent)"""
        m = self.mark
        if row < m["stage0"]:
            return ("MARIO", "", ""), "JUST MARIO"
        if row < m["overlay1"]:
            return ("OPCODE", "ADDRESS", ""), "THE LOADER"
        if row < m["overlay2"]:
            return ("DATA", "DATA", ""), "SCREEN PAINTER"
        if row < m["battle"]:
            return ("DATA", "DATA", ""), "BATTLE ENGINE"
        name = self.saying[row]
        return ("COMMANDS", "STREAM", "STREAM"), caption(name) if name else ""

    @functools.lru_cache(maxsize=400)
    def frame(self, roles, sent):
        """Everything but the numbers and the scrolling part."""
        img = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        self.write(img, None, 12, "CONTROLLER INPUT", WHITE, 2)
        for (_, name, color), x, role in zip(PADS, X, roles):
            self.write(img, x, 40, name, color if role else GREY, 2)
            self.write(img, x, 61, role or "-", GREY)
            self.write(img, x + 1, 76, "ABSTUDLR", GREY, pitch=CELL)
        self.write(img, None, 348, "BYTES SO FAR", GREY)
        self.write(img, None, 396, "NOW SENDING", GREY)
        self.write(img, None, 409, sent or "-", WHITE if sent else GREY, 2)
        return img

    def panel(self, row) -> np.ndarray:
        img = self.frame(*self.stage(row)).copy()
        at = len(self.rows) - 1 - row
        img[TOP : TOP + ROLL] = self.roll[at : at + ROLL // 2].repeat(2, 0)
        self.write(img, None, 360, str(self.bytes[row]), WHITE, 3)
        self.write(img, None, 446, f"FRAME {row}", GREY)
        return img

    def beside(self, picture, row) -> np.ndarray:
        """The 256 x 240 picture of a row, doubled, with the panel at its right."""
        return np.concatenate([picture.repeat(2, 0).repeat(2, 1), self.panel(row)], 1)

    # ---- the whole movie in one picture
    def scenes(self):
        """-> [(row, text)] for the map"""
        m, rounds = self.mark, 0
        out = [(0, "MARIO RUNS"), (m["stage0"], "LOADER"), (m["overlay1"], "SCREEN PAINTER"), (m["overlay2"], "ENGINE")]
        for row, name, *_ in self.events:
            kind = name.split()[0]
            rounds += kind == "ROUND"
            text = f"ROUND {rounds}" if kind == "ROUND" else caption(name)
            if kind not in ("OUT", "BACK", "MENU") and text != out[-1][1]:
                out.append((row, text))
        return out

    def save_map(self, path: Path, per_line=900, dot=2) -> None:
        """One pixel column per frame, 24 buttons high."""
        n, left, high, gap = len(self.rows), 52, 24 * dot + 4, 22
        lines = -(-n // per_line)
        img = np.zeros((lines * (high + gap) + 8, left + per_line + 8, 3), np.uint8)
        free = [0] * lines                                      # up to where a line's captions reach
        for line in range(lines):
            y, first = line * (high + gap) + gap, line * per_line
            self.write(img, 6, y + high // 2 - 4, f"{first:5}", GREY)
            for k, (pad, _, color) in enumerate(PADS):
                part = self.bits[first : first + per_line, pad].T.repeat(dot, 0)
                top = y + k * (8 * dot + 2)
                img[top : top + 8 * dot, left : left + part.shape[1]] = np.where(part[..., None], color, DARK)
        for row, text in self.scenes():
            line, x = row // per_line, left + row % per_line
            y = line * (high + gap) + gap
            if x < free[line] or x + 8 * len(text) > img.shape[1]:
                continue                                        # no room for this caption
            self.write(img, x, y - 11, text, WHITE)
            img[y - 2 : y, x : x + 8 * len(text) - 1] = GREY
            free[line] = x + 8 * len(text) + 12
        Image.fromarray(img).save(path, optimize=True)
