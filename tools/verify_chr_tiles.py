#!/usr/bin/env python3
"""Check your ROM and every tile number in src/smb1_chr_map.inc, and draw the tile sheet.

    python tools/verify_chr_tiles.py [--rom path]     ->  build/smb1_chr_sheet.png

The sheet shows game graphics from your own ROM, so it goes to build/, which Git ignores.
"""
from __future__ import annotations

import argparse
import re
import zlib

from PIL import Image, ImageDraw

import romfile

LINE = re.compile(r"^(TILE_\w+)\s*=\s*\$(\w\w)\s*;\s*(bg|spr) crc=(\w{8})\s*(.*)$")
CHARMAP = re.compile(r"^\.charmap\s+'(.)',\s*\$(\w\w)")
TABLE = {"spr": 0x0000, "bg": 0x1000}
GREY = [(16, 16, 28), (96, 104, 150), (170, 180, 215), (255, 255, 255)]


def tile(chr_rom: bytes, table: str, n: int) -> bytes:
    at = TABLE[table] + n * 16
    return chr_rom[at : at + 16]


def pixels(t: bytes) -> list[list[int]]:
    return [[(t[y] >> 7 - x & 1) | (t[y + 8] >> 7 - x & 1) << 1 for x in range(8)] for y in range(8)]


def read_map():
    text = (romfile.ROOT / "src" / "smb1_chr_map.inc").read_text(encoding="utf-8").splitlines()
    tiles, chars, bad = [], {}, []
    for n, l in enumerate(text, 1):
        if m := LINE.match(l):
            tiles.append((m[1], int(m[2], 16), m[3], int(m[4], 16), m[5]))
        elif m := CHARMAP.match(l):
            chars[m[1]] = int(m[2], 16)
        elif l.startswith(("TILE_", ".charmap")):
            bad.append(f"line {n} cannot be checked: {l}")
    return tiles, chars, bad


def check(chr_rom: bytes) -> list[str]:
    tiles, chars, bad = read_map()
    for name, n, table, crc, _ in tiles:
        if zlib.crc32(tile(chr_rom, table, n)) != crc:
            bad.append(f"{name} = ${n:02X}: tile contents differ")
    # SMB1's own font order: 0-9, A-Z, then the blank tile.
    for i, c in enumerate("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ "):
        if chars.get(c) != i:
            bad.append(f"character {c!r} should be tile ${i:02X}")
        blank = not any(tile(chr_rom, "bg", i))
        if blank != (c == " "):
            bad.append(f"character {c!r}: tile ${i:02X} is {'empty' if blank else 'not empty'}")
    if chars.get("!") != next(n for name, n, *_ in tiles if name == "TILE_BANG"):
        bad.append("'!' is not TILE_BANG")
    return bad


def sheet(chr_rom: bytes) -> Image.Image:
    used = {(t, n) for _, n, t, *_ in read_map()[0]}
    cell, scale, top = 34, 3, 20
    img = Image.new("RGB", (2 * 16 * cell + 24, 16 * (cell + 10) + top), (30, 30, 40))
    d = ImageDraw.Draw(img)
    for k, (table, label) in enumerate((("spr", "$0000 sprites"), ("bg", "$1000 background"))):
        x0 = k * (16 * cell + 24)
        d.text((x0 + 4, 4), f"{label}   (yellow: named in smb1_chr_map.inc)", fill=(255, 255, 255))
        for n in range(256):
            x, y = x0 + n % 16 * cell + 4, top + n // 16 * (cell + 10)
            for r, line in enumerate(pixels(tile(chr_rom, table, n))):
                for c, v in enumerate(line):
                    d.rectangle((x + c * scale, y + r * scale, x + c * scale + 2, y + r * scale + 2), fill=GREY[v])
            hot = (table, n) in used
            if hot:
                d.rectangle((x - 2, y - 2, x + 25, y + 25), outline=(255, 210, 60))
            d.text((x + 5, y + 26), f"{n:02X}", fill=(255, 210, 60) if hot else (150, 150, 165))
    return img


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rom", help="your SMB1 dump (default: found in roms/ or here)")
    rom = romfile.load(p.parse_args().rom)
    vertical = rom.header[6] & 1
    print(f"ROM ok: mapper {rom.mapper}, PRG {len(rom.prg) >> 10} KB, CHR {len(rom.chr) >> 10} KB, "
          f"{'vertical' if vertical else 'HORIZONTAL'} mirroring, SHA-1 {rom.sha1}")
    if not vertical:
        raise SystemExit("header says horizontal mirroring; SMB1 is vertical")
    bad = check(rom.chr)
    if bad:
        raise SystemExit("CHR map FAILED:\n  " + "\n  ".join(bad))
    tiles, chars, _ = read_map()
    romfile.BUILD.mkdir(exist_ok=True)
    out = romfile.BUILD / "smb1_chr_sheet.png"
    sheet(rom.chr).save(out)
    print(f"CHR map ok: {len(tiles)} tiles match by CRC-32, {len(chars)} characters; {out.name} written")


if __name__ == "__main__":
    main()
