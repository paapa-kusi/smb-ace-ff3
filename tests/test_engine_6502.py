#!/usr/bin/env python3
"""Headless tests of every stage on a strict 6502 (tools/nes6502.py). No ROM needed.

    python tests/test_engine_6502.py -v
"""
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import asm6502  # noqa: E402
import encode_ace_inputs as ace  # noqa: E402
from nes6502 import FRAME, NES, Fault  # noqa: E402

U = asm6502.build(verbose=False)
BOSS, SCREEN, LOADER = (U[k] for k in ("ff3_boss", "ff3_screen", "stage1_loader"))
S = BOSS["sym"]
A, B, UP, DOWN = 0x80, 0x40, 0x08, 0x04
FIGHT, THROW, GUARD, NONE, CURAJA, ARISE, FLARE, BAHAMUT = range(8)
HERO, FOE = range(4), 4


def painted():
    """The machine right after ff3_screen.bin has run."""
    n = NES(((0x300, 0x300 + len(SCREEN["code"])),))
    n.ram[0x300 : 0x300 + len(SCREEN["code"])] = SCREEN["code"]
    for i in range(0x80):
        n.ram[i] = 0xA5
    n.vbl = 0
    n.run(lambda n: n.pc == LOADER["org"])
    return n


PAINTED = painted()


class Battle:
    def __init__(self, seed=1):
        n = self.n = NES(((0x300, 0x300 + len(BOSS["code"])),))
        for k in ("vram", "pal", "oam"):
            setattr(n, k, bytearray(getattr(PAINTED, k)))
        n.ram[:] = PAINTED.ram
        n.ram[0x300:0x800] = BOSS["code"].ljust(1280, b"\0")
        n.mask, n.pc, n.s = 0x1E, 0x300, 0xFF
        n.wr(0x2001, 0x1E)
        n.cyc, n.edge = 5000.0, FRAME
        n.writes.clear()
        self.queue = []
        n.on_frame = lambda _: (self.queue.pop(0) if self.queue else 0, 0)
        self["rng_seed"] = seed

    def __getitem__(self, name):
        return self.n.ram[S["zp_" + name]]

    def __setitem__(self, name, v):
        self.n.ram[S["zp_" + name]] = v

    def hp(self, i):
        return self.n.ram[S["zp_hp_lo"] + i] | self.n.ram[S["zp_hp_hi"] + i] << 8

    def set_hp(self, i, v):
        self.n.ram[S["zp_hp_lo"] + i], self.n.ram[S["zp_hp_hi"] + i] = v & 0xFF, v >> 8

    def res(self, i):
        return self.n.ram[S["zp_hero_res"] + i]

    def set_res(self, i, v):
        self.n.ram[S["zp_hero_res"] + i] = v

    def to(self, label, frames=2000):
        """Run to a label, or fail after some frames."""
        stop, end = S[label], self.n.frame + frames
        self.n.step()
        self.n.run(lambda n: n.pc == stop or n.frame > end)
        if self.n.pc != stop:
            raise Fault(f"{label} not reached")
        return self

    def frames(self, k):
        end = self.n.frame + k
        self.n.run(lambda n: n.frame >= end)
        return self

    def press(self, *buttons):
        for b in buttons:
            self.queue += [b] * 2 + [0] * 3
        return self.frames(len(self.queue) + 2)

    def call(self, label, a=0, x=0, y=0, c=0):
        """JSR to a routine and return when it does."""
        n = self.n
        n.a, n.x, n.y, n.c = a, x, y, c
        n.s = 0xFD
        n.ram[0x1FE], n.ram[0x1FF] = 0xFE, 0x02  # returns to $02FF
        n.pc, n.vbl, n.w = S[label], 0, 0
        n.run(lambda n: n.pc == 0x2FF)
        return self

    def round(self, cmds):
        """Resolve a round with these four commands, up to the boss's turn (or the end)."""
        for i, c in enumerate(cmds):
            self.n.ram[S["zp_queued_cmd"] + i] = c
            self.n.ram[S["zp_hero_flags"] + i] = int(c == GUARD)
        self.n.pc = S["Resolve"]
        return self.until("Boss", "Victory")

    def until(self, *labels, frames=3000):
        stops, end = {S[l] for l in labels}, self.n.frame + frames
        self.n.step()
        self.n.run(lambda n: n.pc in stops or n.frame > end)
        if self.n.pc not in stops:
            raise Fault(f"none of {labels} reached")
        return self

    def row(self, y, x0=0, x1=32):
        t = {v: chr(k) for k, v in CHARS.items()}
        return "".join(t.get(v, "?") for v in self.n.vram[y * 32 + x0 : y * 32 + x1])


def _chars():
    a = asm6502.Assembler(0)
    a.read(asm6502.SRC / "smb1_chr_map.inc")
    a.assemble()
    return a.charmap


CHARS = _chars()


class Build(unittest.TestCase):
    def test_sizes(self):
        self.assertLessEqual(len(BOSS["code"]), 1280)
        self.assertLessEqual(len(SCREEN["code"]), 512)
        self.assertLess(LOADER["org"] + len(LOADER["code"]), 0x100)

    def test_assembler_rejects_an_oversized_payload(self):
        limit = asm6502.UNITS
        asm6502.UNITS = (("ff3_boss", 0x300, len(BOSS["code"]) - 1),)
        try:
            with self.assertRaises(SystemExit):
                asm6502.build(verbose=False)
        finally:
            asm6502.UNITS = limit


class Screen(unittest.TestCase):
    def test_leaves_the_loader_alone_and_asks_for_five_pages(self):
        self.assertFalse({a for a in PAINTED.writes if LOADER["org"] <= a < 0x100} - {S["load_end"]})
        self.assertEqual(PAINTED.ram[S["load_end"]], 8)

    def test_tables(self):
        r = PAINTED.ram
        self.assertEqual([r[S["zp_hp_lo"] + i] | r[S["zp_hp_hi"] + i] << 8 for i in range(5)], [9999] * 4 + [65535])
        self.assertEqual(list(r[S["zp_hero_res"] : S["zp_hero_res"] + 4]), [8, 8, 99, 99])

    def test_sprite_zero_covers_solid_tiles(self):
        y, x = PAINTED.oam[0] + 1, PAINTED.oam[3]
        self.assertEqual(PAINTED.vram[y // 8 * 32 + x // 8], S["TILE_FRAME_H"])

    def test_paints_between_two_sprite_zero_hits(self):
        """Starting where the loader leaves off, it must finish before the next hit."""
        n = NES(((0x300, 0x500),))
        n.ram[0x300 : 0x300 + len(SCREEN["code"])] = SCREEN["code"]
        n.run(lambda n: n.pc == LOADER["org"])
        self.assertLess(n.cyc, FRAME * 0.9)
        self.assertGreater(n.cyc, FRAME * 0.1)


class Menus(unittest.TestCase):
    def test_draws_menu_and_status(self):
        b = Battle().frames(20)
        self.assertEqual([b.row(20 + 2 * i, 3, 10).strip() for i in HERO], ["FIGHT", "THROW", "GUARD", ""])
        self.assertEqual(b.row(20, 14, 27), "NIN1  9999 08")
        self.assertEqual(b.row(26, 14, 27), "SAG2  9999 99")
        self.assertEqual(b.row(2, 6, 24).strip(), "CLOUD OF DARKNESS")

    def test_full_selection(self):
        b = Battle().frames(12)
        b.press(DOWN, A).frames(8)
        b.press(DOWN, DOWN, A).frames(8)
        self.assertEqual(b.row(26, 3, 10), "BAHAMUT")
        b.press(UP, A).frames(8)
        b.press(A)
        q = S["zp_queued_cmd"]
        self.assertEqual(list(b.n.ram[q : q + 4]), [THROW, GUARD, BAHAMUT, CURAJA])
        f = S["zp_hero_flags"]
        self.assertEqual(list(b.n.ram[f : f + 4]), [0, 1, 0, 0])
        self.assertEqual(b["game_state"], S["ST_RESOLVE"])

    def test_b_starts_over_and_drops_guard(self):
        b = Battle().frames(12)
        b.press(DOWN, DOWN, A).frames(8)
        self.assertEqual(b["active_hero"], 1)
        b.press(B).frames(8)
        self.assertEqual(b["active_hero"], 0)
        self.assertEqual(b["hero_flags"], 0)

    def test_cannot_pick_what_cannot_be_paid(self):
        b = Battle()
        b.set_res(0, 0)
        b.frames(12).press(DOWN, A)
        self.assertEqual(b["active_hero"], 0, "THROW without shurikens")
        b.press(DOWN, DOWN, A)
        self.assertEqual(b["active_hero"], 0, "the empty fourth line")

    def test_the_fallen_are_skipped(self):
        b = Battle()
        b.set_hp(0, 0)
        b.set_hp(1, 0)
        b.frames(14)
        self.assertEqual(b["active_hero"], 2)


class Combat(unittest.TestCase):
    def dealt(self, cmd, hero, seed, barrier=0):
        b = Battle(seed)
        b["boss_flags"] = barrier
        for i in HERO:
            if i != hero:
                b.set_hp(i, 0)
        b.round([cmd] * 4)
        return 65535 - b.hp(FOE), b

    def test_fight(self):
        for seed in (0, 77, 130, 255):
            d, _ = self.dealt(FIGHT, 0, seed)
            self.assertTrue(6200 <= d <= 8400, d)
            self.assertAlmostEqual(self.dealt(FIGHT, 0, seed, 1)[0], d // 2, delta=1)

    def test_throw(self):
        for barrier in (0, 1):
            d, b = self.dealt(THROW, 1, 9, barrier)
            self.assertEqual((d, b.res(1), b["boss_flags"]), (9999, 7, barrier))

    def test_flare_and_bahamut_shatter(self):
        d, b = self.dealt(FLARE, 2, 9, 1)
        self.assertTrue(8192 <= d <= 9215, d)
        self.assertEqual((b.res(2), b["boss_flags"]), (87, 0))
        d, b = self.dealt(BAHAMUT, 3, 9, 1)
        self.assertEqual((d, b.res(3), b["boss_flags"]), (9999, 81, 0))

    def test_shattering_keeps_her_charge(self):
        _, b = self.dealt(FLARE, 2, 9, 0x83)
        self.assertEqual(b["boss_flags"], 0x82)

    def test_curaja(self):
        b = Battle(3)
        for i, v in enumerate((1000, 9000, 0, 1)):
            b.set_hp(i, v)
        b.round([GUARD, GUARD, GUARD, CURAJA])
        up = b.hp(0) - 1000
        self.assertTrue(5376 <= up <= 6399, up)
        self.assertIn(f"{up} HP", b.row(2, 6, 27), "the number shown is the number healed")
        self.assertEqual((b.hp(1), b.hp(2), b.hp(3)), (9999, 0, 1 + up))
        self.assertEqual(b.res(3), 91)

    def test_arise_raises_one(self):
        b = Battle()
        for i in (0, 1):
            b.set_hp(i, 1)
            b["dmg"], b.n.ram[S["zp_dmg"] + 1] = 100, 0
            b.call("Hurt", x=i)
        colour = b.n.ram[S["zp_obj_attr"] + 1]
        b.round([GUARD, GUARD, ARISE, GUARD])
        self.assertEqual(sorted((b.hp(0), b.hp(1))), [0, 9999])
        self.assertEqual(b.res(2), 85)
        self.assertNotEqual(b.n.ram[S["zp_obj_attr"] + 1], colour)
        self.assertEqual(b.n.ram[S["zp_obj_attr"] + 1], S["FLIP"])

    def test_overkill_stops_at_zero_and_wins(self):
        b = Battle()
        b.set_hp(FOE, 9998)
        b.round([THROW, FIGHT, FLARE, FLARE])
        self.assertEqual((b.n.pc, b.hp(FOE)), (S["Victory"], 0))
        b.frames(20)
        self.assertEqual(b["game_state"], S["ST_VICTORY"])
        self.assertEqual(b.row(2, 6, 16).strip(), "VICTORY!")
        b.frames(300)

    def test_guard_halves(self):
        for guard in (0, 1):
            b = Battle()
            b.n.ram[S["zp_hero_flags"] + 2] = guard
            b["dmg"], b.n.ram[S["zp_dmg"] + 1] = 5001 & 0xFF, 5001 >> 8
            b.call("Hurt", x=2)
            self.assertEqual(9999 - b.hp(2), 2500 if guard else 5001)


class Boss(unittest.TestCase):
    def turn(self, hp, seed=5, flags=0, count=3):
        b = Battle(seed)
        b.set_hp(FOE, hp)
        b["boss_flags"], b["boss_count"] = flags, count
        b.n.x, b.n.pc = 4, S["Boss"]
        said = []
        b.n.run(lambda n: self._watch(n, said) or n.pc in (S["Round"], S["End"]))
        return b, said

    @staticmethod
    def _watch(n, said):
        if n.pc == S["Perform"]:
            said.append(n.y)
        return False

    def test_phase_1_beam_and_lash(self):
        for seed in (0, 90, 200):
            b, said = self.turn(0x8000, seed)
            self.assertEqual(said, [S["ACT_BEAM"], S["ACT_LASH"]])
            lost = sorted(9999 - b.hp(i) for i in HERO)
            self.assertEqual(lost[0], lost[2], "the beam hits everybody alike")
            self.assertTrue(3584 <= lost[0] <= 4607, lost)
            self.assertTrue(5120 <= lost[3] - lost[0] <= 6143, lost)

    def test_phase_2_barrier_every_third_round(self):
        b, said = self.turn(0x7FFF, count=2)
        self.assertEqual((said[0], b["boss_count"]), (S["ACT_BEAM"], 1))
        b, said = self.turn(0x4000, count=1)
        self.assertEqual((said, b["boss_count"], b["boss_flags"]), ([S["ACT_BARRIER"], S["ACT_LASH"]], 3, 1))
        b, _ = self.turn(0x4000, count=1, flags=1)
        self.assertEqual(b["boss_flags"], 1, "a barrier that still stands is not raised twice")

    def test_phase_3_charges_then_fires_twice_as_hard(self):
        b, said = self.turn(0x3FFF)
        self.assertEqual((said, b["boss_flags"]), ([S["ACT_CHARGE"], S["ACT_LASH"]], 0x82))
        b, said = self.turn(0x3FFF, flags=0x82)
        self.assertEqual((said, b["boss_flags"]), ([S["ACT_DOUBLE"], S["ACT_LASH"]], 0x80))
        lost = sorted(9999 - b.hp(i) for i in HERO)
        self.assertTrue(7168 <= lost[0] <= 8191, lost)

    def test_lash_finds_the_last_one_standing(self):
        for alive in HERO:
            for seed in range(4):
                b = Battle(seed)
                for i in HERO:
                    b.set_hp(i, 9999 if i == alive else 0)
                b.n.pc = S["Lash"]
                b.until("Round")
                self.assertLess(b.hp(alive), 9999)

    def test_game_over(self):
        b = Battle()
        for i in HERO:
            b.set_hp(i, 1)
        b.n.x, b.n.pc = 4, S["Boss"]
        b.until("End")
        b.frames(20)
        self.assertEqual(b["game_state"], S["ST_GAMEOVER"])
        self.assertEqual(b.row(2, 6, 16).strip(), "GAME OVER")


class Text(unittest.TestCase):
    def test_every_banner_fits_and_leaves_the_rest_alone(self):
        """A string as long as the window would make the padding loop wrap: 256 stray tiles."""
        for name in [k for k in S if k[0] == "s" and k[1].isupper()]:
            b = Battle().frames(8)
            before = bytes(b.n.vram)
            b.call("Banner", x=S[name] - S["Str"])
            changed = {i for i in range(0x800) if b.n.vram[i] != before[i]}
            window = set(range(0x46, 0x46 + 21))
            status = {0x280 + 64 * r + c for r in range(4) for c in range(20, 28)}
            self.assertLessEqual(changed, window | status, name)

    def test_the_fanfare_repeats_its_own_bar(self):
        b = Battle()
        b["music_bar"] = 16
        b.frames(4).n.apu_log.clear()
        b.frames(256)
        lead = {v for _, a, v in b.n.apu_log if a == 0x4002}
        self.assertEqual(lead, set(b.n.ram[S["Arp"] + 16 : S["Arp"] + 20]))


class Numbers(unittest.TestCase):
    def test_every_number(self):
        b = Battle()
        at = S["Str"]
        for v in list(range(0, 10000, 7)) + [9, 10, 99, 100, 999, 1000, 9990, 9999]:
            b["num"] = v & 0xFF
            b.call("ToDec", a=v >> 8, x=0)
            self.assertEqual("".join(map(str, b.n.ram[at : at + 4])), f"{v:04}")


class Hardware(unittest.TestCase):
    """The strict machine faults on stray reads, writes, opcodes, and late VRAM access."""

    def test_a_whole_battle_stays_in_bounds(self):
        b = Battle(17)
        n, shown = b.n, set()
        rounds = 0
        while b["game_state"] not in (S["ST_VICTORY"], S["ST_GAMEOVER"]) and rounds < 12:
            rounds += 1
            menu = [[A], [DOWN, A], [DOWN, DOWN, A], [A]] if rounds % 2 else [[DOWN, A], [A], [A], [UP, A]]
            b.frames(10)
            while b["game_state"] == S["ST_SELECT"]:
                b.press(*menu[b["active_hero"] & 3]).frames(8)
            b.until("Round", "End", frames=4000)
            b.frames(12)
            shown.add(b.row(2, 6, 27).strip())
        self.assertIn(b["game_state"], (S["ST_VICTORY"], S["ST_GAMEOVER"]))
        lo, hi = 0x300 + len(BOSS["code"]), 0x800
        self.assertFalse([a for a in n.writes if a >= 0x300 and not S["Str"] <= a < S["Arp"]], "code was modified")
        self.assertFalse([a for a in n.writes if S["zp_hero_res"] + 4 <= a < 0x100], "zero page past the map")
        self.assertGreater(n.low_stack, 0xE0)

    def test_one_frame_per_frame(self):
        """No frame overruns: the engine's counter moves with the PPU's."""
        b = Battle().frames(10)
        f0, c0 = b.n.frame, b["frame_lo"]
        b.frames(200)
        self.assertEqual(b["frame_lo"] - c0 & 0xFF, b.n.frame - f0 & 0xFF)

    def test_music(self):
        b = Battle().frames(4)
        b.n.apu_log.clear()
        b.frames(512)
        lead = [v for _, a, v in b.n.apu_log if a == 0x4002]
        bass = [v for _, a, v in b.n.apu_log if a == 0x400A]
        self.assertEqual((len(lead), len(bass)), (64, 32))
        self.assertEqual((len(set(lead)), len(set(bass))), (9, 4))


class Movie(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = ace.Movie(U)

    def test_round_trip(self):
        path = asm6502.BUILD / "test_roundtrip.fm2"
        self.m.write_fm2(path)
        ace.verify(path, self.m, U)

    def test_round_trip_notices_one_wrong_button(self):
        path = asm6502.BUILD / "test_roundtrip.fm2"
        self.m.write_fm2(path)
        head, rows = ace.read_fm2(path)
        i = self.m.mark["overlay2"] + 100
        p1, p2 = ace.fm2_to_pads(rows[i])
        rows[i] = ace.pads_to_fm2(p1 ^ 1, p2)
        path.write_text("\n".join(head + rows))
        with self.assertRaises(SystemExit):
            ace.verify(path, self.m, U)

    def test_bk2_prefix_reads_like_the_fm2(self):
        import zipfile
        names = "Up Down Left Right Start Select B A".split()
        key = "LogKey:#Reset|Power|" + "".join(f"#P{p} " + f"|P{p} ".join(names) + "|" for p in (1, 2))
        bits = [ace.BUTTONS.index(c) for c in "UDLRTSBA"]
        pad = lambda v: "".join("X" if v >> b & 1 else "." for b in bits)
        rows = [f"|..|{pad(a)}|{pad(b)}|" for a, b in map(ace.fm2_to_pads, self.m.prefix_rows)]
        path = asm6502.BUILD / "test_prefix.bk2"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Input Log.txt", "\n".join(["[Input]", key, *rows, "[/Input]"]))
        buttons = lambda m: [ace.fm2_to_pads(l) for l in m.lines()]
        self.assertEqual(buttons(ace.Movie(U, path)), buttons(self.m))

    def test_every_value_can_be_typed(self):
        rec = ace.recipes()
        self.assertEqual(len(rec), 256)
        for v, (first, *rest) in rec.items():
            x = ace.REGS[first]
            for op in rest:
                x = ace.UNARY[op](x)
            self.assertEqual(x, v)

    def test_loader_takes_both_overlays_from_the_controllers(self):
        """The real loader, fed the real rows by a machine that only knows controllers."""
        pads, start = self.m.pads, ace.HANDOFF_ROW
        n = NES(((0x80, 0xC6), (0x300, 0x800)))
        for a, v in self.m.cells.items():
            n.ram[a] = v
        n.pc, n.mask, n.sp0_armed = 0x80, 0x1E, True
        n.oam[0], n.cyc, n.edge = 0x18, VB + 33 * 341 / 3, FRAME
        row = [self.m.mark["overlay1"] - start]
        n.vbl = 0

        def feed(_):
            r = row[0]
            row[0] += 1
            return pads[r] if r < len(pads) else (0, 0)

        n.on_frame = feed
        n.sp0 = 1
        n.run(lambda n: n.pc == 0x300)
        self.assertEqual(bytes(n.ram[0x300 : 0x300 + len(SCREEN["code"])]), SCREEN["code"])
        n.step()
        n.run(lambda n: n.pc == 0x300)
        self.assertEqual(bytes(n.ram[0x300 : 0x300 + len(BOSS["code"])]), BOSS["code"])
        self.assertEqual(row[0], len(pads), "every row used exactly once")


VB = 2273.3

if __name__ == "__main__":
    unittest.main()
