"""Every animation of the Director's Cut, as frames of tiles, sprites, colours and sound.

Each function builds one Stream (tools/compile_streams.py). Coordinates are pixels; (64, 92) is
the core of the Cloud of Darkness. Sprites 0-16 are free for effects, 9-16 of them hold the
barrier while it is up. The heroes stand at HOME; whoever acts stands 14 pixels further left.

Nothing flashes the whole screen: colours change on parts of it, and no more than three times
a second.
"""
from __future__ import annotations

import math

from compile_streams import CHAIN, CHARS, FLIP, FX, HEAD, HEROES, HOME, LADY, OFF, VFLIP, Stream

CORE = (60, 88)                 # top left corner of a sprite in the middle of her
SPARK, STAR1, STAR2 = 0x64, 0x8D, 0xE4
SLASH, ORB, RING, COIN = 0xEE, 0x75, 0x74, 0x61
BLANK, SOLID1, SOLID2, SOLID3, NOISE1, NOISE2 = 0x24, 0x25, 0x26, 0x27, 0xF3, 0xEC

# Palettes per phase: her body, the void inside her, and (for sprites) the figure and the tendrils.
BODY = ((0x04, 0x1A, 0x24), (0x05, 0x13, 0x25), (0x06, 0x0F, 0x16))
VOID = ((0x04, 0x06, 0x16), (0x07, 0x18, 0x28), (0x06, 0x16, 0x27))
FIGURE = ((0x13, 0x2A, 0x30), (0x15, 0x28, 0x30), (0x06, 0x27, 0x30))
FIRE = (0x16, 0x27, 0x30)
DARK = (0x0F, 0x0F, 0x0F)
DIM = (0x0F, 0x0F, 0x00)        # for palette 6: the fallen use it too, so it never goes black
# Palette 7 (FIRE) never changes, because heroes with little HP wear it.
# Her outline, screen rows 5-16: first column and width.
OUTLINE = ((7, 2), (4, 8), (3, 10), (2, 12), (2, 12), (4, 8), (4, 8), (3, 10), (2, 12), (2, 12), (2, 12), (5, 6))
HERO_NAMES = ("NIN1", "NIN2", "SAG1", "SAG2")


def mood(s, phase):
    """Her colours for a phase."""
    s.pal(1, *BODY[phase]).pal(2, *VOID[phase]).pal(6, *FIGURE[phase])


def damage(s):
    """The blow lands: the core writes the number in front of this."""
    return s.tiles(2, 2, [CHARS[c] for c in "      DMG!".ljust(17)]).cue()


def boom(s, first, x, y, attr=3):
    """A 16x16 firework burst centred on (x, y), in two frames."""
    s.spr(first, [(y - 8, 0x66, attr, x - 8), (y - 8, 0x66, attr | FLIP, x)]).wait(1)
    return s.spr(first + 2, [(y, 0x66, attr | VFLIP, x - 8), (y, 0x66, attr | FLIP | VFLIP, x)])


FOUR = ((-4, -4), (4, -4), (-4, 4), (4, 4))


def tone(s, volume, sweep, period):
    """Pulse 2. The hardware fades and bends it by itself."""
    return s.sound(4, volume).sound(5, sweep).sound(6, period & 255).sound(7, 8 | period >> 8)


# ---- small ones -------------------------------------------------------------------------------------
def step(h, dx):
    s = Stream(f"{'OUT' if dx < 0 else 'BACK'} {HERO_NAMES[h]}")
    s.move(*HEROES[h], dx, 0, 7)
    return s


def menu(h):
    s = Stream(f"MENU {HERO_NAMES[h]}")
    first, n = HEROES[h]
    s.move(first, n, -14, 0, 7)
    names = ("FIGHT", "THROW", "GUARD", "") if h < 2 else ("CURAJA", "ARISE", "FLARE", "BAHAMUT")
    for i, name in enumerate(names):
        s.wait(4)
        s.tiles(20 + 2 * i, 3, [ord(c) - 55 for c in name] + [BLANK] * (7 - len(name)))
    return s


def round_(phase):
    s = Stream(f"ROUND {phase + 1}")
    s.text(("CLOUD OF DARKNESS", "THE VOID", "ANNIHILATION")[phase]).wait(1)
    s.tiles(2, 20, [0x19, phase + 1])
    return s


def ko(h):
    s = Stream(f"KO {HERO_NAMES[h]}")
    first, n = HEROES[h]
    x, y = HOME[first][3], HOME[first][0]
    tone(s, 0x86, 0x8B, 0x140)
    s.wait(4)
    if h < 2:                   # kneeling
        s.spr(first, [(OFF, 0xFC, 0, x), (OFF, 0xFC, 0, x + 8),
                      (y + 8, 0x09, 2 | FLIP, x), (y + 8, 0x08, 2 | FLIP, x + 8)])
        t = s.t                 # the other half in the very next frame
        s.wait(1).keep(t)
        s.spr(first + 4, [(y + 16, 0x59, 2 | FLIP, x), (y + 16, 0x58, 2 | FLIP, x + 8),
                          (y + 24, 0x5A, 2, x), (y + 24, 0x5A, 2 | FLIP, x + 8)])
    else:                       # fallen on the head
        s.spr(first, [(y + 8 * r, 0xCF - r, 2 | VFLIP | FLIP * c, x + 8 * c) for r in range(3) for c in (0, 1)])
    return s.wait(10)


# ---- the party ----------------------------------------------------------------------------------------
def fight(h):
    s = Stream(f"FIGHT {HERO_NAMES[h]}")
    first, n = HEROES[h]
    s.text("FIGHT")
    s.vel(first, n, -6).wait(8).vel(first, n)
    s.wait(2)
    cuts = ((36, 60, 6, 6), (92, 62, -6, 6), (34, 108, 6, -6), (90, 112, -6, -6))
    for i, (x, y, dx, dy) in enumerate(cuts):
        attr = 3 | (FLIP if dx * dy > 0 else 0)
        s.copies(FX, 4, y, SLASH, attr, x)
        s.vels(FX, [(dx, dy), (dx * 5 // 6, dy * 5 // 6), (dx * 4 // 6, dy * 4 // 6), (dx // 2, dy // 2)])
        s.shake(1 + i % 2, 0, 3 + i)
        s.wait(8)
    s.vel(FX, 4).shake(0).wait(3)
    damage(s)
    s.vel(first, n, 6).wait(8).vel(first, n)
    s.hide(FX, 4)
    return s


def throw(h):
    s = Stream(f"THROW {HERO_NAMES[h]}")
    x, y = HOME[HEROES[h][0]][3] - 30, HOME[HEROES[h][0]][0] + 8
    s.text("THROW").wait(2)
    up = (STAR1, 3), (STAR1, 3 | FLIP), (STAR2, 3), (STAR2, 3 | FLIP)
    down = (STAR2, 3 | VFLIP), (STAR2, 3 | FLIP | VFLIP), (STAR1, 3 | VFLIP), (STAR1, 3 | FLIP | VFLIP)
    star = lambda pos, look: s.spr(FX, [(y, *part, x) for (x, y), part in zip(pos, look)])
    pos = [(x + i % 2 * 8, y + i // 2 * 8) for i in range(4)]
    star(pos, up)
    tone(s, 0x84, 0x9A, 0x0A0)
    s.wait(1)
    dx, dy, n = CORE[0] - 4 - x, CORE[1] - 4 - y, 18
    arc = lambda i, k: (i % 2 * 8 + x + dx * k, i // 2 * 8 + y + dy * k - 26 * math.sin(math.pi * k))
    for f in range(0, n, 3):
        if f and f % 6 == 0:    # it spins: upside down and back
            star(pos, down if f % 12 else up)
        pos = s.paths(FX, pos, lambda i, k: arc(i, (f + 3 * k) / n), 3, every=3, stop=False)
    s.vel(FX, 4).wait(4)        # frozen for four frames
    s.hide(FX, 4).wait(1)
    boom(s, FX + 4, *(c + 4 for c in CORE)).shake(2, 2, 6)
    s.wait(2).vels(FX + 4, FOUR).wait(9)
    s.vel(FX + 4, 4).hide(FX + 4, 4).shake(0)
    return damage(s)


def orbs(n, radius, k0=0.0):
    """n points on a circle around the core; where(i, k) spirals into it."""
    def where(i, k):
        a = 2 * math.pi * (i / n + 0.55 * k + k0)
        r = radius * (1 - k)
        return CORE[0] + r * math.sin(a), CORE[1] - r * math.cos(a) * 0.86
    return where


def flare(phase):
    s = Stream(f"FLARE {phase + 1}")
    s.text("FLARE")
    where = orbs(8, 58)
    pos = [tuple(map(round, where(i, 0))) for i in range(8)]
    for i in range(0, 8, 2):    # the ring lights up in pairs
        s.wait(3)
        s.spr(FX + i, [(pos[j][1], SPARK, 3, pos[j][0]) for j in (i, i + 1)])
    s.wait(3)
    tone(s, 0xBF, 0xA2, 0x3F0)
    s.paths(FX, pos, where, 24, every=4, stop=False)
    s.pal(1, 0x16, 0x27, 0x30).pal(2, 0x27, 0x37, 0x30)
    s.wait(1).shake(2, 2, 13)
    s.wait(1)
    s.vels(FX, [(-5, -5), (5, -5), (-5, 5), (5, 5), (0, -7), (7, 0), (0, 7), (-7, 0)])
    s.wait(5).pal(1, 0x06, 0x16, 0x26).pal(2, 0x16, 0x26, 0x27)
    s.wait(3).vel(FX, 8).wait(1).hide(FX, 8)
    s.wait(3).pal(1, *BODY[phase]).pal(2, *VOID[phase]).shake(0)
    return damage(s)


def curaja():
    s = Stream("CURAJA")
    s.text("CURAJA")
    tone(s, 0xBF, 0x00, 0x0D5)
    spots = [(170, 74), (186, 70), (204, 98), (192, 104), (176, 130), (194, 128), (212, 150), (198, 154)]
    tiles = (COIN, SPARK, RING, SPARK)
    for i in range(0, 8, 2):
        s.wait(3)
        s.spr(FX + i, [(y, tiles[(i + j) // 2 % 4], 1, x) for j, (x, y) in enumerate(spots[i : i + 2])])
        s.sound(6, (0xD5, 0xA9, 0x8E, 0x6A)[i // 2])
    s.wait(1).vel(FX, 8, 0, -2)
    s.text("        HP").cue()
    for i in range(0, 8, 2):    # a second wave from below
        s.wait(7)
        s.spr(FX + i, [(y + 8, tiles[(i + j) // 2 % 4], 1, x + 4) for j, (x, y) in enumerate(spots[i : i + 2])])
        s.sound(6, (0x54, 0x47, 0x3F, 0x35)[i // 2])
    return s.wait(14).vel(FX, 8).wait(1).hide(FX, 8).sound(4, 0x80)


def arise(h):
    s = Stream(f"ARISE {HERO_NAMES[h]}")
    first, n = HEROES[h]
    home = HOME[first : first + n]
    x, y = home[0][3], home[0][0]
    col, bottom = x // 8, min(17, (y + n * 4) // 8)
    width = 2 if x % 8 == 0 else 3
    s.text("ARISE")
    s.pal(3, 0x28, 0x38, 0x30)
    tone(s, 0xBF, 0xAB, 0x3F0)
    rows = bottom - 4 + 1
    for r in range(0, rows, 3): # a pillar of light comes down
        s.wait(7)
        for c in range(width):
            s.run(4 + r, col + c, min(3, rows - r), SOLID2 if c == 1 else SOLID1, down=True)
    s.wait(3)
    risen = [(y, tile, attr & ~3 | 2, x) for y, tile, attr, x in home]  # the core dresses the living
    t = s.t
    s.spr(first, risen[: n // 2]).wait(1).spr(first + n // 2, risen[n // 2 :]).keep(t).wait(9)
    s.cue().wait(6)
    s.vel(first, n, 0, -2).wait(5).vel(first, n, 0, 2).wait(5).vel(first, n).wait(6)
    for c in range(width):
        s.wait(3)
        s.run(4, col + c, rows, BLANK, down=True)
    return s


# Bowser is the dragon, put together as SMB1 does it, with a wing of triangles on his back.
# Sorted by rows: 2 + 5 + 5 + 3 + 2 sprites.
DRAGON = (
    (32, -8, 0x7E, VFLIP), (40, -8, 0x7E, FLIP),
    (0, 0, 0xBE, 0), (8, 0, 0xBF, 0), (24, 0, 0x7E, VFLIP), (32, 0, 0x7E, FLIP), (40, 0, 0x7E, FLIP),
    (0, 8, 0xC0, 0), (8, 8, 0xC1, 0), (16, 8, 0xC3, 0), (24, 8, 0xC4, 0), (32, 8, 0x7E, FLIP),
    (0, 16, 0xC2, 0), (16, 16, 0xC5, 0), (24, 16, 0xC6, 0),
    (16, 24, 0xC7, 0), (24, 24, 0xC8, 0))
MOUTH = 7                       # open: tiles $CA $C9 instead of $C0 $C1


def bahamut(phase):
    s = Stream(f"BAHAMUT {phase + 1}")
    s.text("BAHAMUT")
    x, y = 214, 247             # he waits above the picture while the arena goes dark
    d = [(y + dy, t, 3 | f, x + dx) for dx, dy, t, f in DRAGON]
    for i in range(0, 12, 4):
        s.wait(5)
        s.spr(FX + i, d[i : i + 4])
        if i:                   # one shade darker, and another one
            s.pal(1, *(max(c - 8 * i + 16, c & 0x0F) if c != 0x0F else c for c in BODY[phase]))
    s.wait(5).pal(1, *DARK).pal(2, *DARK).pal(6, *DIM)
    tone(s, 0xBF, 0x8C, 0x120)
    s.wait(9)
    s.spr(FX + 12, d[12:]).wait(1)          # his feet are the first to show
    s.move(FX, 17, -96, 49, 30)
    x, y = x - 96, y + 49 - 256
    s.wait(1).sound(12, 10).shake(1, 0, 10)
    s.wait(1).spr(FX + MOUTH, [(y + 8, 0xCA, 3, x), (y + 8, 0xC9, 3, x + 8)])
    s.text("MEGA FLARE")
    s.wait(12)
    s.copies(LADY, 6, y + 9, SPARK, 3, x - 7).wait(1)
    s.vels(LADY, [(-1, 1), (-2, 2), (-2, 3), (-3, 4), (-4, 5), (-5, 6)])
    tone(s, 0xBF, 0xA3, 0x200)
    s.wait(9).vel(LADY, 6)
    s.wait(1).pal(1, 0x16, 0x06, 0x27).pal(2, 0x27, 0x37, 0x30).shake(3, 2, 14)
    s.wait(15)
    s.vels(LADY, [(-3, 1), (-2, 3), (1, 4), (3, 3), (4, 1), (3, -2)]).wait(1)
    s.pal(1, 0x06, 0x0F, 0x16).pal(2, 0x16, 0x26, 0x27)
    s.wait(10).pal(1, *DARK).pal(2, *DARK).shake(0)
    s.vel(LADY, 6).wait(1).hide(LADY, 6).wait(1)
    s.wait(8)
    s.vel(FX, 17, -4, -7)       # he leaves the way he came, row by row
    s.wait(7).hide(FX, 7).wait(2).hide(FX + 7, 8).wait(1).hide(FX + 15, 2).vel(FX, 17)
    damage(s).wait(4)           # late: if a barrier breaks, the number has to wait for that
    s.spr(LADY, HOME[LADY : LADY + 3]).wait(2)
    s.spr(LADY + 3, HOME[LADY + 3 : LADY + 6]).wait(4)
    mood(s, phase)
    return s.sound(12, 4)


# ---- Cloud of Darkness ---------------------------------------------------------------------------------------
BEAM = ((0x14, 0x24, 0x30), (0x12, 0x2C, 0x30), (0x15, 0x25, 0x30))
FIRST, LAST = 14, 30            # columns the beams cross


def cone(col, top=4, bottom=17, tip=11):
    """Rows of a beam at a column: narrow at her, all of the party's height at the end."""
    k = min(1, (col - FIRST + 2) / 10)
    a, b = round(tip - (tip - top) * k), round(tip + (bottom - tip) * k)
    return a, b - a + 1


def charge_orbs(s, n, radius, frames, first=FX, every=4):
    where = orbs(n, radius)
    pos = [tuple(map(round, where(i, 0))) for i in range(n)]
    s.spr(first, [(y, SPARK, 3, x) for x, y in pos[: n // 2]]).wait(2)
    s.spr(first + n // 2, [(y, SPARK, 3, x) for x, y in pos[n // 2 :]]).wait(1)
    s.paths(first, pos, where, frames, every=every)


def recoil(s, frames=5):
    s.vel(18, 28, 2).wait(frames)
    s.vel(18, 28, -2).wait(frames)
    return s.vel(18, 28)


def gather(s, reach=44):
    """Six orbs fall straight into her at one pixel a frame. That takes so little data that the
    beam's columns arrive meanwhile."""
    ways = ((0, -1), (1, -1), (1, 1), (0, 1), (-1, 1), (-1, -1))
    for i in (0, 3):
        s.spr(FX + i, [(CORE[1] + reach * dy, SPARK, 3, CORE[0] + reach * dx) for dx, dy in ways[i : i + 3]]).wait(1)
    s.vels(FX, [(-dx, -dy) for dx, dy in ways]).wait(reach)
    return s.vel(FX, 6).wait(1).hide(FX, 6)


def heart(s, rows):
    """The white-hot middle of a beam, one row at a time."""
    for row in rows:
        s.run(row, FIRST, LAST - FIRST + 1, SOLID3).wait(2)
    return s


def beam(phase):
    s = Stream(f"BEAM {phase + 1}")
    s.text("PARTICLE BEAM")
    s.pal(3, *BEAM[phase]).wait(1)
    tone(s, 0xBF, 0xCB, 0x3F0)
    gather(s)
    s.sound(12, 13).sound(14, 12).sound(15, 8)
    tone(s, 0xBF, 0xC4, 0x100)
    t = s.t = s.t + 2
    s.shake(2, 0, 13)
    cols = range(FIRST, LAST + 1)
    for i, col in enumerate(cols):          # a front from left to right, its bright heart behind it
        a, n = cone(col)
        s.t = t + 11 * i // 4 + 1
        s.run(a, col, n, SOLID1, down=True)
        s.t = t + 3 * i + 12
        m = max(2, n - 6)
        s.run(a + (n - m) // 2, col, m, SOLID2, down=True)
    s.wait(1).keep(t).sound(14, 14).sound(15, 8)
    heart(s, (11, 10, 12))
    damage(s)
    t = s.t = s.t + 1
    recoil(s)
    for i, col in enumerate(cols):          # and it is gone the way it came
        s.t = t + 3 * i + 14
        a, n = cone(col)
        s.run(a, col, n, BLANK, down=True)
    return s.wait(1).keep(t).shake(0).sound(12, 4)


def double():
    s = Stream("DOUBLE BEAM")
    s.text("DOUBLE").banner("DOUBLE PARTICLE BEAM!")
    s.pal(3, 0x16, 0x27, 0x30).wait(2)
    tone(s, 0xBF, 0xC4, 0x100)
    s.wait(20)
    s.sound(12, 14)
    for k, (top, bottom, tip, rows) in enumerate(((4, 10, 8, (7, 8)), (11, 17, 14, (14, 13, 15)))):
        s.shake(3, 0, 13 + k)
        t = s.t
        for col in range(FIRST, LAST + 1):
            s.wait(2 if k == 0 else 3)
            a, n = cone(col, top, bottom, tip)
            s.run(a, col, n, (SOLID2, SOLID1)[k], down=True)
        s.keep(t).wait(1).vel(18, 28, 2)
        heart(s, rows).vel(18, 28, -2).wait(2 * len(rows)).vel(18, 28)
    damage(s)
    t = s.t
    for col in range(FIRST, LAST + 1):
        s.wait(3)
        s.run(4, col, 14, BLANK, down=True)
    return s.keep(t).banner("").shake(0).sound(12, 4)


def lash(t):
    s = Stream(f"LASH {HERO_NAMES[t]}")
    first, n = HEROES[t]
    k = t // 2
    head, chain = HEAD[k], CHAIN[k]
    dx = HOME[first][3] - 16 - HOME[head][3]
    dy = HOME[first][0] + n * 2 - 8 - HOME[head][0]
    reach = 13                  # frames
    links = [(round((dx + 12) * k / 3 / reach), round(dy * k / 3 / reach)) for k in (1, 2)]
    s.text("DARK LASH").wait(4)
    s.vel(head, 4, -2).wait(6).vel(head, 4)     # it winds up
    s.wait(3)
    tone(s, 0x84, 0x9B, 0x180)
    s.wait(1)
    s.vels(chain, links)        # the tentacle's links spread along the way
    s.move(head, 4, dx + 12, dy, reach)
    s.vel(chain, 2)
    s.wait(1).shake(2, 1, 5)
    s.vel(first, n, 3).wait(1)
    boom(s, FX, HOME[first][3] + 4, HOME[first][0] + n * 2)
    s.wait(2).vel(first, n).wait(3).hide(FX, 4)
    damage(s).shake(0)
    s.wait(3).vel(first, n, -3).wait(4).vel(first, n)
    s.vels(chain, [(-x, -y) for x, y in links])
    s.move(head, 4, -dx, -dy, reach)
    return s.vel(chain, 2)


def drain(t):
    s = Stream(f"DRAIN {HERO_NAMES[t]}")
    x, y = HOME[HEROES[t][0]][3], HOME[HEROES[t][0]][0] + 8
    s.text("VOID DRAIN")
    tone(s, 0xBF, 0xB3, 0x100)
    n = (x - 6 - CORE[0]) // 5  # frames from the hero to her
    t = s.t + 1
    for i in range(6):          # it leaves in a string of orbs, and she swallows each one
        s.t = t + 8 * i
        s.spr(FX + i, [(y + i * 5 % 12, SPARK if i % 2 else ORB, 2, x - 6)])
        s.vel(FX + i, 1, -5, round((CORE[1] - y) / n))
        s.t += n
        s.hide(FX + i, 1).vel(FX + i, 1)
    s.keep(t).shake(1, 0, 9)
    damage(s).wait(6)
    return s.shake(0)


SHIELD = [(CORE[0] + round(56 * math.sin(math.pi * (i + 0.5) / 4)),
           CORE[1] - round(52 * math.cos(math.pi * (i + 0.5) / 4))) for i in range(8)]


def barrier():
    s = Stream("BARRIER")
    s.text("VOID BARRIER").wait(4)
    for color in (1, 2):        # it closes in gold, then takes on her own colour
        for i in range(0, 8, 2):
            s.spr(FX + 9 + i, [(y, ORB, color, x) for x, y in SHIELD[i : i + 2]])
            tone(s, 0x86, 0x00, (0xA0, 0x90, 0x80, 0x6A)[i // 2] // color).wait(8)
    return s.wait(4)


def shatter():
    s = Stream("BREAK")
    s.banner("BARRIER BROKEN!")     # the number of the blow stands above it: no text here
    for i in range(0, 8, 4):
        s.wait(1).spr(FX + 9 + i, [(y, ORB, 2, x) for x, y in SHIELD[i : i + 4]])
    s.wait(5)
    tone(s, 0x85, 0x92, 0x040).wait(1).shake(2, 1, 4)
    s.vels(FX + 9, [(4, -1), (6, -3), (6, 3), (4, 1), (-4, 1), (0, 4), (0, -4), (-4, -1)])
    s.wait(9).vel(FX + 9, 8).wait(1).hide(FX + 9, 8).shake(0)
    return s.wait(16).banner("")


def charge():
    s = Stream("CHARGE")
    s.text("CHARGING").banner("CHARGING HYPER-VOID!")
    tone(s, 0xBF, 0xCB, 0x3F0)
    for k in range(3):
        s.wait(3)
        charge_orbs(s, 6, 56 - 6 * k, 20, every=5)
        s.wait(1)
        s.pal(2, *((0x16, 0x27, 0x30), VOID[2])[k % 2])
        s.shake(1 if k < 2 else 2, 0, 10 + k)
    s.hide(FX, 6)
    return s.wait(4).shake(0).banner("").pal(2, *VOID[2])


def phase(n):
    s = Stream(f"PHASE {n + 1}")
    s.text("").tiles(2, 20, [0x19, n + 1]).banner(("", "THE VOID CONDENSES!", "ANNIHILATION PROTOCOL!")[n])
    s.shake(2, 1, 14)
    s.sound(12, 12)
    tone(s, 0xBF, 0x8D, 0x100)
    old = BODY[n - 1]
    for k in range(3):          # her colours boil over into the next phase
        s.wait(14).pal(1, *(BODY[n] if k % 2 == 0 else old))
        s.pal(2, *(VOID[n] if k % 2 == 0 else VOID[n - 1]))
    s.pal(6, *FIGURE[n])
    s.hide(FX + 9, 8)           # a barrier that was never broken goes with the old shape
    if n == 2:                  # the tendrils catch fire
        for k in range(2):
            x, y = HOME[HEAD[k]][3], HOME[HEAD[k]][0]
            s.wait(6)
            boom(s, FX + 4 * k, x + 8, y + 8).wait(1)
            s.vels(FX + 4 * k, ((-1, -2), (1, -2), (-1, -1), (1, -1)))
        s.wait(12).vel(FX, 8).wait(1).hide(FX, 8)
    s.shake(0)
    return s.wait(24).banner("").sound(12, 4)


def death():
    s = Stream("DEATH")
    s.text("").pal(1, 0x16, 0x26, 0x30)
    tone(s, 0xBF, 0x8E, 0x060)
    s.sound(12, 14)
    s.wait(15)                  # the blow hangs in the air
    s.pal(1, *BODY[2])
    t = s.t
    for k in range(2):          # both tendrils burst
        x, y = HOME[HEAD[k]][3], HOME[HEAD[k]][0]
        s.shake(3, 1, 12).hide(CHAIN[k], 2).wait(1)
        boom(s, HEAD[k], x + 8, y + 8).wait(2)
        s.vels(HEAD[k], [(x, y * 3 // 4) for x, y in FOUR])
        s.wait(5).vel(HEAD[k], 4).wait(3).hide(HEAD[k], 4).wait(2)
    s.keep(t).wait(6)
    s.sound(14, 15).sound(15, 8)
    t = s.t
    for i, row in enumerate(range(5, 17)):      # she dissolves from the top down
        s.run(row, *OUTLINE[i], NOISE1 if i % 2 else NOISE2)
        if row in (9, 10, 11):
            s.hide(LADY + 2 * (row - 9), 2)
        if i in (6, 10):                        # embers rise
            s.copies(FX + i // 10 * 2, 2, row * 8, SPARK, 3, (52, 76)[i // 10])
            s.vels(FX + i // 10 * 2, [(-1, -1), (1, -1)])
        s.wait(3)
        if i:
            s.run(row - 1, *OUTLINE[i - 1], BLANK)
        s.wait(3)
    s.keep(t)
    s.run(16, *OUTLINE[11], BLANK)
    s.shake(0).wait(12).vel(FX, 4).wait(1).hide(FX, 4)
    return s.sound(12, 4).wait(20)


# The victory music: the fanfare that ends every Final Fantasy battle, then a vamp of our own.
# (frame, lead, harmony, bass); None keeps what sounds.
FANFARE = ((0, "C5", "G4", "C3"), (8, "C5", "G4", None), (16, "C5", "G4", None), (24, "C5", "G4", None),
           (48, "G#4", "D#4", "G#2"), (72, "A#4", "F4", "A#2"), (96, "C5", "G4", "C3"),
           (112, "A#4", "F4", "A#2"), (120, "C5", "E4", "C3"))
VAMP = 192                      # where it starts, and how long it is
CHORDS = (("C3", "C5 E5 G5 E5"), ("A#2", "A#4 D5 F5 D5"), ("G#2", "G#4 C5 D#5 C5"), ("A#2", "A#4 D5 F5 G5"))
SCALE = "C C# D D# E F F# G G# A A# B".split()


def period(note, cycles=16):
    """2A03 timer value; the triangle takes 32 cycles per step."""
    hz = 440 * 2 ** ((SCALE.index(note[:-1]) - 9) / 12 + int(note[-1]) - 4)
    return round(1789773 / cycles / hz) - 1


class Voice:
    """One sound channel. Writes the pitch only when it changes: every register costs three bytes."""

    def __init__(self, s, reg, cycles=16):
        self.s, self.reg, self.cycles, self.now = s, reg, cycles, None

    def play(self, note):
        p = period(note, self.cycles)
        if p & 255 != self.now:
            self.now = p & 255
            self.s.sound(self.reg + 2, self.now)
        self.s.sound(self.reg + 3, 8 | p >> 8)      # strikes the note again


def cheer(fallen):
    s = Stream(f"CHEER {fallen:04b}")
    s.text("VICTORY!")
    up = [h for h in range(4) if not fallen >> h & 1]
    lead, harmony, bass = Voice(s, 4), Voice(s, 0), Voice(s, 8, 32)
    s.sound(4, 0x86).sound(5, 8).sound(0, 0x46).sound(8, 0xFF)
    start = s.wait(1).t
    for at, *notes in FANFARE:
        s.t = start + at
        if at == 120:           # the last one rings
            s.sound(4, 0x8C).sound(0, 0x4C)
        for voice, note in zip((lead, harmony, bass), notes):
            if note:
                voice.play(note)
    s.t = start + VAMP
    s.sound(4, 0x84).sound(0, 0x50)                 # the harmony rests
    for bar, (root, tune) in enumerate(CHORDS):
        for i, note in enumerate(tune.split()):
            s.t = start + VAMP + 48 * bar + 12 * i
            lead.play(note)
            if i % 2 == 0:
                bass.play(root)
    for k, h in enumerate(h for h in up if h < 2):  # a fist in the air
        first, n = HEROES[h]
        x, y = HOME[first][3], HOME[first][0]
        pose = [(y + 8 * (p // 2), 0x20 + (p ^ 1), FLIP, x + 8 * (p % 2)) for p in range(8)]
        s.t = start + 24 + 24 * k
        s.spr(first, pose[:4]).wait(1).spr(first + 4, pose[4:])
    for at in (120, 216, 312):  # everybody jumps, one after the other
        for i, h in enumerate(up):
            for step, dy in enumerate((-2, -1, 1, 2, 0)):
                s.t = start + at + 4 * i + 5 * step
                s.vel(*HEROES[h], 0, dy)
    s.t = start + 2 * VAMP - 1
    s.sound(8, 0x80)
    return s.keep(0)


def gameover():
    s = Stream("GAME OVER")
    s.text("GAME OVER").banner("THE WORLD FADES TO VOID")
    s.wait(20).pal(1, *DARK)    # this stream repeats, so every colour only ever goes dark
    s.wait(20).pal(2, *DARK)
    s.wait(20).pal(6, *DIM)
    return s.wait(20)


# ---- numbers, as in src/ff3_director_ram.inc ---------------------------------------------------------------------
NUMBERS = dict(FIGHT=0, THROW=1, CURAJA=4, ARISE=5, FLARE=6, BAHAMUT=7, BEAM=8, DOUBLE=9, LASH=10, DRAIN=11,
               BARRIER=12, CHARGE=13, BREAK=14, PHASE=15, KO=16, DEATH=17, ROUND=18, GAMEOVER=19, OUT=20,
               BACK=21, MENU=22)


def streams() -> dict[int, Stream]:
    out = {}

    def add(name, make, whos):
        for w in whos:
            out[(w << 5 | NUMBERS[name]) + 1] = make(w)
    every = range(4)
    add("FIGHT", fight, (0, 1))
    add("THROW", throw, (0, 1))
    add("CURAJA", lambda _: curaja(), (2, 3))
    add("ARISE", arise, every)
    add("FLARE", flare, range(3))
    add("BAHAMUT", bahamut, range(3))
    add("BEAM", beam, range(2))
    add("DOUBLE", lambda _: double(), (2,))
    add("LASH", lash, every)
    add("DRAIN", drain, every)
    add("CHARGE", lambda _: charge(), (0,))
    add("BARRIER", lambda _: barrier(), (0,))
    add("BREAK", lambda _: shatter(), (0,))
    add("PHASE", phase, (1, 2))
    add("KO", ko, every)
    add("DEATH", lambda _: death(), (0,))
    add("ROUND", round_, range(3))
    add("GAMEOVER", lambda _: gameover(), (0,))
    add("OUT", lambda h: step(h, -14), every)
    add("BACK", lambda h: step(h, 14), every)
    add("MENU", menu, every)
    for fallen in range(15):
        out[0x80 | fallen] = cheer(fallen)
    return out
