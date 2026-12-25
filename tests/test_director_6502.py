#!/usr/bin/env python3
"""Headless tests of the Director's Cut on a strict 6502 (tools/nes6502.py). No ROM needed.

The machine faults on stray reads and writes, unexpected opcodes, execution outside the
payload, and on any PPU access while the picture is being drawn.

    python tests/test_director_6502.py -v
"""
import copy
import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import asm6502  # noqa: E402
import choreography  # noqa: E402
import compile_streams as cs  # noqa: E402
import director  # noqa: E402
import encode_ace_inputs as ace  # noqa: E402
import verify_chr_tiles  # noqa: E402
from nes6502 import NES  # noqa: E402

U = asm6502.build(verbose=False)
STREAMS = cs.build(verbose=False)
NAMES = {n: s.name for n, s in choreography.streams().items()}
NUMBER = {v: k for k, v in reversed(NAMES.items())}
MOVIE = director.build_movie(U)
CORE, SIDE = U["ff3_director_core"], U["ff3_director_side"]
S = CORE["sym"]
FIGHT, THROW, GUARD, NONE, CURAJA, ARISE, FLARE, BAHAMUT = range(8)
NIN1, NIN2, SAG1, SAG2, BOSS = range(5)
TEST = 0x3F                         # a free stream number, for packets made up by a test
_READY = director.Console(U, STREAMS, MOVIE)


class Battle(director.Console):
    """A copy of the console right after the engine arrived: loader and overlays already ran."""

    def __new__(cls, *_):
        c = copy.deepcopy(_READY)
        c.__class__ = cls
        return c

    def __init__(self, seed=None):
        self.ram = self.nes.ram
        if seed is not None:
            self.ram[S["zp_rng"]] = seed

    def z(self, name, i=0):
        return self.ram[S["zp_" + name] + i]

    def put(self, name, v, i=0):
        self.ram[S["zp_" + name] + i] = v

    def set_hp(self, i, v):
        self.put("hp_lo", v & 255, i)
        self.put("hp_hi", v >> 8, i)

    def until(self, *labels, frames=6000):
        stops, end, n = {S[l] for l in labels}, self.nes.frame + frames, self.nes
        n.step()
        n.run(lambda n: n.pc in stops or n.frame > end)
        if n.pc not in stops:
            raise AssertionError(f"none of {labels} reached")
        return self

    def round(self, cmds):
        """These four commands, up to the boss's turn or the end of the battle."""
        self.until("Select")
        for i, c in enumerate(cmds):
            self.put("queued", c, i)
            if not self.z("flags", i) & 0x80:
                self.put("flags", int(c == GUARD), i)
        self.nes.pc = S["Resolve"]
        return self.until("Boss", "Victory")

    def foe(self, act):
        """One act of hers, from the boss's turn."""
        n = self.nes
        n.a, n.pc = act, S["Foe"]
        n.push(0x02), n.push(0xFE)
        n.exec_ranges = n.exec_ranges + ((0x2FF, 0x300),)
        end = n.frame + 3000
        n.run(lambda n: n.pc == 0x2FF or n.frame > end)
        if n.pc != 0x2FF:
            raise AssertionError("her act does not end")
        n.exec_ranges = n.exec_ranges[:-1]
        n.pc = S["Boss"]
        return self

    def played(self):
        return [NAMES[r] for _, r in self.streamer.log]

    def stream(self, packets, name=None):
        """Have the core ask for a stream and run it to its end. packets: bytes, or a known name."""
        for _ in range(600):
            if not self.z("req"):
                break
            self.frames(1)
        if name is None:
            packets += bytes(len(packets) & 1)      # they travel in pairs
            self.streamer.streams = {**self.streamer.streams, TEST: bytes([20, TEST]) + packets}
            self.put("req", TEST)
        else:
            self.put("req", NUMBER[name])
        k = 0
        while self.z("req"):
            self.frames(1)
            k += 1
            if k > 600:
                raise AssertionError("the stream does not end")
        return k

    def text(self, row, a, b):
        chars = {v: k for k, v in cs.CHARS.items()}
        return "".join(chars.get(v, "?") for v in self.nes.vram[row * 32 + a : row * 32 + b])


class Size(unittest.TestCase):
    def test_core_fits_between_0300_and_07ff(self):
        self.assertEqual(CORE["org"], 0x300)
        self.assertLessEqual(len(CORE["code"]), 1280)

    def test_side_code_stays_below_the_stack(self):
        self.assertGreaterEqual(SIDE["org"], S["RING"] + cs.RING)
        self.assertLessEqual(SIDE["org"] + len(SIDE["code"]), S["STACK_FLOOR"])
        self.assertEqual(SIDE["org"] + len(SIDE["code"]), director.SIDE_END)

    def test_overlay_is_loaded_in_whole_pages(self):
        self.assertLessEqual(len(U["ff3_director_screen"]["code"]), 1024)


class Screen(unittest.TestCase):
    def test_sprites_are_where_the_choreography_thinks(self):
        b = Battle()
        oam = [tuple(b.ram[0x200 + 4 * i : 0x204 + 4 * i]) for i in range(64)]
        for i in range(18, 64):
            y, tile, attr, x = cs.HOME[i]
            self.assertEqual(oam[i][1:], (tile, attr, x), f"sprite {i}")
            self.assertLessEqual(abs(oam[i][0] - y), 2 if i >= 46 else 0, f"sprite {i}")

    def test_status_window(self):
        b = Battle().frames(20)
        self.assertEqual([b.text(r, 20, 28) for r in (20, 22, 24, 26)], [" 9999  8"] * 2 + [" 9999 99"] * 2)
        self.assertEqual(b.text(2, 2, 28), "CLOUD OF DARKNESS P1 60000")

    def test_every_tile_is_a_named_smb1_tile(self):
        """Nothing on screen but tiles that verify_chr_tiles.py compares with a real ROM."""
        tiles, chars, _ = verify_chr_tiles.read_map()
        sprites = {n for _, n, k, *_ in tiles if k == "spr"}
        back = {n for _, n, k, *_ in tiles if k == "bg"} | set(chars.values())
        for s in choreography.streams().values():
            for ops in s.at.values():
                for o in ops:
                    if o[0] == 1:
                        self.assertLessEqual(set(o[4:]), back, s.name)
                    elif o[0] == 2:
                        used = {o[4]} if o[2] & 0x80 else set(o[4::4])
                        self.assertLessEqual(used, sprites, s.name)
        self.assertLessEqual({o[1] for o in cs.HOME if o[0] != cs.OFF}, sprites)
        self.assertLessEqual(set(_READY.nes.vram[:0x3C0]), back)


class Packets(unittest.TestCase):
    """Every opcode, as bytes on controllers 2 and 4."""

    def setUp(self):
        self.b = Battle().until("Select").frames(60)
        self.b.nes.writes.clear()
        self.b.put("cue", 0)

    def test_01_tiles(self):
        b, v = self.b, self.b.nes.vram
        b.stream(bytes([1, 0x21, 0x0F, 3, 10, 11, 12, 1, 0x61, 0x10, 2, 7, 8,
                        1, 0x21, 0x92, 0x85, 0x25, 1, 0x61, 0x13, 0x83, 0x26, 0xFF, 0]))
        self.assertEqual(list(v[0x10F:0x110]) + [v[0x110], v[0x111]], [10, 7, 12])
        self.assertEqual((v[0x110], v[0x130]), (7, 8), "bit 6: downwards")
        self.assertEqual(list(v[0x191:0x198]), [0x24] + [0x25] * 5 + [0x24], "bit 7: a run")
        self.assertEqual([v[0x113 + 32 * i] for i in range(4)], [0x26] * 3 + [0x24])

    def test_02_sprites(self):
        b = self.b
        before = bytes(b.ram[0x200:0x300])
        b.stream(bytes([2, 1, 2, 50, 0x64, 3, 60, 70, 0x65, 2, 80, 2, 5, 0x83, 90, 0x74, 1, 100, 0xFF, 0]))
        want = bytearray(before)
        want[4:12] = bytes([50, 0x64, 3, 60, 70, 0x65, 2, 80])
        want[20:32] = bytes([90, 0x74, 1, 100]) * 3
        self.assertEqual(bytes(b.ram[0x200:0x200 + 17 * 4]), bytes(want[: 17 * 4]))

    def test_03_palette(self):
        self.b.stream(bytes([3, 3, 0x0F, 1, 2, 3, 3, 6, 0x0F, 4, 5, 6, 0xFF, 0]))
        self.assertEqual(list(self.b.nes.pal[13:16]), [1, 2, 3])
        self.assertEqual(list(self.b.nes.pal[25:28]), [4, 5, 6])

    def test_04_shake_and_noise(self):
        b = self.b
        b.nes.apu_log.clear()
        b.stream(bytes([4, 3, 2, 9, 0xFF]))
        self.assertEqual((b.z("shake_x"), b.z("shake_y")), (3, 2))
        self.assertIn((0x400E, 9), [(a, v) for _, a, v in b.nes.apu_log])
        b.nes.apu_log.clear()
        b.stream(bytes([4, 0, 0, 0, 0xFF]))
        self.assertEqual((b.z("shake_x"), b.z("shake_y")), (0, 0))
        self.assertNotIn(0x400E, [a for _, a, _ in b.nes.apu_log], "0 is silent")

    def test_05_sound_register(self):
        self.b.nes.apu_log.clear()
        self.b.stream(bytes([5, 4, 0x9F, 5, 0xF7, 0x33, 0xFF, 0]))
        log = [(a, v) for _, a, v in self.b.nes.apu_log]
        self.assertIn((0x4004, 0x9F), log)
        self.assertIn((0x4007, 0x33), log, "the register number is masked")

    def test_06_velocity(self):
        b = self.b
        b.stream(bytes([2, 0, 0x82, 50, 0x64, 3, 60, 6, 0, 2, 0x9A, 0x79, 0x84, 6, 0, 0x82, 0, 0xFF, 0]))
        self.assertEqual(list(b.ram[0x200:0x208]), [55, 0x64, 3, 70, 45, 0x64, 3, 65])

    def test_07_cue_and_waits(self):
        b = self.b
        n = b.stream(bytes([0x80 | 20, 7, 0, 0xFF]))
        self.assertGreaterEqual(b.z("cue"), 1)
        self.assertGreaterEqual(n, 20 + 20)

    def test_shake_moves_the_picture(self):
        b, seen, plain = self.b, set(), NES.wr

        def wr(a, v):
            if a == 0x2005:
                seen.add(v)
            plain(b.nes, a, v)

        b.frames(8)
        b.nes.wr = wr
        b.frames(8)
        self.assertEqual(seen, {0})
        b.put("shake_x", 3)
        b.put("shake_y", 2)
        b.frames(8)
        self.assertEqual(seen, {0, 3, 2})

    def allowed(self):
        side = range(S["RING"], S["RING"] + cs.RING)
        return (set(range(0x00, S["BobV"])) - set(range(S["ZCODE"], S["zp_req"]))
                | set(range(S["zp_hp_lo"], S["STATE_END"])) | set(range(0x80, S["ZTABLES"]))
                | set(side) | set(range(S["STACK_FLOOR"], 0x300)))

    def test_garbage_cannot_write_outside_its_buffers(self):
        """1,500 frames of noise on controllers 2 and 4: sprites, velocities, ring and state may
        change, but never code, tables or the side block."""
        rnd = random.Random(4)
        b = Battle().until("Select").frames(40)
        n = b.nes
        n._drawing = lambda: False          # noise does not care about vblank ...
        plain = NES.wr

        def wr(a, v):
            if a == 0x2007 and n.vaddr & 0x3FFF < 0x2000:
                n.vaddr += 1                # ... or CHR-ROM, which ignores writes
                return
            plain(n, a, v)

        n.wr = wr
        n.writes.clear()
        for _ in range(30):
            b.streamer.data = bytes([1, TEST]) + bytes(rnd.choice((rnd.randrange(256), rnd.randrange(8)))
                                                      for _ in range(100))
            b.streamer.at = 0
            for k in ("on", "wait", "head"):
                b.put(k, 0)
            b.put("tail", 0xFF)
            b.put("req", TEST)
            b.frames(50)
        self.assertEqual({hex(a) for a in n.writes - self.allowed()}, set())

    def test_every_stream_plays_to_its_end(self):
        """All of them in the strict machine: in vblank, in bounds, and everything cleaned up."""
        b = Battle().until("Select").frames(60)
        b.nes.writes.clear()
        arena = range(4 * 32, 19 * 32)
        for name in dict.fromkeys(NAMES.values()):
            phase = 2 if name in ("CHARGE", "DOUBLE BEAM") else int(name[-1]) - 1 if name[-2:] in (" 1", " 2", " 3") else 0
            c = copy.deepcopy(b)
            c.ram = c.nes.ram
            look = lambda p: {1: choreography.BODY[p], 2: choreography.VOID[p], 6: choreography.FIGURE[p], 7: choreography.FIRE}
            for n, colors in look(phase - name.startswith("PHASE")).items():
                c.nes.pal[4 * n + 1 : 4 * n + 4] = bytes(colors)
            pictures = [c.nes.vram[i] for i in arena]
            rest = bytes(c.nes.pal[16:24])
            c.stream(None, name)
            with self.subTest(name, check="left behind"):
                self.assertEqual((c.z("shake_x"), c.z("shake_y")), (0, 0), "it still shakes")
                self.assertEqual(bytes(c.nes.pal[16:24]), rest, "the party's colours")
                if name not in ("DEATH", "GAME OVER"):
                    self.assertEqual([c.nes.vram[i] for i in arena], pictures, "tiles in the arena")
                    for n, colors in look(phase).items():
                        self.assertEqual(tuple(c.nes.pal[4 * n + 1 : 4 * n + 4]), tuple(colors), f"palette {n}")
                shown = [i for i in range(17) if c.ram[0x201 + 4 * i] != 0xFC and c.ram[0x200 + 4 * i] < 0xEF
                         and not c.ram[0x202 + 4 * i] & 0x20]       # the loader's sprite 0 is behind a wall
                self.assertEqual(shown, list(range(9, 17)) if name == "BARRIER" else [], "effect sprites")
        for name in dict.fromkeys(NAMES.values()):
            with self.subTest(name):
                c = copy.deepcopy(b)
                c.ram = c.nes.ram
                before = [(c.ram[0x203 + 4 * i], c.ram[0x200 + 4 * i]) for i in range(64)]
                c.stream(None, name)
                after = [(c.ram[0x203 + 4 * i], c.ram[0x200 + 4 * i]) for i in range(64)]
                if not name.startswith(("OUT", "BACK", "MENU", "CHEER", "KO", "DEATH", "ARISE NIN1")):
                    self.assertEqual(before[18:], after[18:], "somebody did not return")
                self.assertFalse(any(c.ram[0x80 : 0x80 + 46]), "something still moves")
                self.assertEqual({hex(a) for a in c.nes.writes - self.allowed()}, set())
                self.assertGreater(0x100 + c.nes.low_stack, S["STACK_FLOOR"])


    def test_a_missed_vblank_changes_nothing(self):
        """Reading $2002 just as vblank begins hides it. The streamer notices and sends the pair again."""
        def play(lost):
            b = Battle()
            script = iter([(FIGHT, GUARD, FLARE, CURAJA), (THROW,) * 4])
            human = director.Player(list(script), seed=3)
            tick, held = [None], [0]

            def player(c):              # fingers follow the picture, so they wait as well
                if c["frame"] != tick[0]:
                    tick[0], held[0] = c["frame"], human(c)
                return held[0]

            b.player = player
            start = b.nes.frame
            b.nes.lost = {start + k for k in lost}
            b.frames(1100 + len(lost))
            return b

        plain = play(())
        rnd = random.Random(1)
        shaken = play(set(rnd.sample(range(5, 1000), 90)))
        self.assertGreater(len(plain.played()), 8)
        self.assertEqual(shaken.played(), plain.played())
        self.assertEqual(director.differences(bytes(plain.ram), bytes(shaken.ram)), [])
        self.assertEqual(plain.nes.vram, shaken.nes.vram)


class Rules(unittest.TestCase):
    def test_random_numbers_do_not_repeat_early(self):
        b, seen = Battle(), []
        for _ in range(255):
            b.frames(1)
            seen.append(b.z("rng"))
        self.assertEqual(len(set(seen)), 255)

    def test_she_leaves_the_fallen_alone(self):
        for act in ("ACT_LASH", "ACT_DRAIN"):
            for alive in range(4):
                b = Battle(40 + alive).round([GUARD] * 4)
                for i in range(4):
                    b.put("flags", 0 if i == alive else 0x80, i)
                    b.set_hp(i, 9999 if i == alive else 0)
                b.foe(S[act])
                self.assertLess(b.hp(alive), 9999)
                self.assertEqual([b.hp(i) for i in range(4) if i != alive], [0] * 3)

    def test_a_new_phase(self):
        b = Battle(9)
        b.put("barrier", 1)
        b.set_hp(BOSS, 100)
        b.round((GUARD, THROW, GUARD, GUARD))
        self.assertEqual((b.z("phase"), b.z("barrier"), b.hp(BOSS)), (1, 0, 55000))
        self.assertIn("PHASE 2", b.played())
        b.set_hp(BOSS, 100)
        b.round((GUARD, THROW, GUARD, GUARD))
        self.assertEqual((b.z("phase"), b.hp(BOSS)), (2, 45000))
        b.set_hp(BOSS, 100)
        b.round((GUARD, THROW, GUARD, GUARD)).frames(260)
        self.assertEqual((b.z("phase"), b.hp(BOSS)), (3, 0))

    def test_her_two_acts_in_every_phase(self):
        want = {0: [("BEAM 1", "LASH")] * 2,
                1: [("BARRIER", "DRAIN"), ("BEAM 2", "LASH"), ("BEAM 2", "DRAIN"), ("BARRIER", "DRAIN")],
                2: [("CHARGE", "LASH"), ("DOUBLE BEAM", "LASH"), ("CHARGE", "LASH")]}
        hers = ("BEAM", "DOUBLE", "LASH", "DRAIN", "BARRIER", "CHARGE")
        for phase, rounds in want.items():
            b = Battle(9)
            if phase:
                b.put("phase", phase - 1)
                b.set_hp(BOSS, 100)
                b.round((GUARD, THROW, GUARD, GUARD))
            else:
                b.round([GUARD] * 4)
            for acts in rounds:
                for i in range(4):
                    b.set_hp(i, 9999)
                before = len(b.played())
                b.until("Round")
                got = [n for n in b.played()[before:] if n.startswith(hers)]
                self.assertEqual([g.startswith(a) for g, a in zip(got, acts)], [True, True], (phase, got))
                self.assertEqual(len(got), 2)
                b.round([GUARD] * 4)

    def test_a_number_stays_for_forty_frames(self):
        b = Battle(9)
        b.until("Select")
        b.put("queued", FIGHT, NIN1)
        for i in range(1, 4):
            b.put("queued", GUARD, i)
        b.nes.pc = S["Resolve"]
        b.until("ShowNum")
        n = b.nes.frame
        b.until("StepBack")
        self.assertIn(b.nes.frame - n, (40, 41))

    def test_every_blow_has_one_cue(self):
        for s in choreography.streams().values():
            blows = ("FIGHT", "THROW", "CURAJA", "ARISE", "FLARE", "BAHAMUT", "BEAM", "DOUBLE", "LASH", "DRAIN")
            cues = sum(o[0] == 7 for ops in s.at.values() for o in ops)
            self.assertEqual(cues, int(s.name.startswith(blows)), s.name)

    def damage(self, cmds, setup=lambda b: None, seeds=(1, 77, 180)):
        for seed in seeds:
            b = Battle(seed)
            setup(b)
            hp = b.hp(BOSS)
            b.round(cmds)
            yield hp - b.hp(BOSS), b

    def test_fight_throw_flare_bahamut(self):
        idle = [GUARD] * 4
        for who, cmd, lo, hi in ((NIN1, FIGHT, 5800, 7450), (NIN2, THROW, 9999, 9999),
                                 (SAG1, FLARE, 8500, 8700), (SAG2, BAHAMUT, 9999, 9999)):
            for lost, b in self.damage([cmd if i == who else c for i, c in enumerate(idle)]):
                self.assertTrue(lo <= lost <= hi, (cmd, lost))

    def test_prices(self):
        b = Battle(5).round((THROW, THROW, FLARE, BAHAMUT))
        self.assertEqual([b.z("res", i) for i in range(4)], [7, 7, 87, 81])
        b = Battle(5)
        b.set_hp(NIN1, 100)
        b.round((GUARD, GUARD, CURAJA, GUARD))
        self.assertEqual(b.z("res", SAG1), 91)

    def test_barrier_halves_fight_and_not_throw(self):
        up = lambda b: b.put("barrier", 1)
        for lost, b in self.damage((FIGHT, GUARD, GUARD, GUARD), up):
            self.assertTrue(2900 <= lost <= 3725, lost)
            self.assertEqual(b.z("barrier"), 1)
        for lost, b in self.damage((GUARD, THROW, GUARD, GUARD), up, seeds=(3,)):
            self.assertEqual(lost, 9999)

    def test_magic_breaks_the_barrier(self):
        for cmd in (FLARE, BAHAMUT):
            b = Battle(9)
            b.put("barrier", 1)
            b.round((GUARD, GUARD, cmd, GUARD))
            self.assertEqual(b.z("barrier"), 0)
            self.assertIn("BREAK", b.played())

    def test_curaja_heals_the_living(self):
        b = Battle(9)
        for i, v in enumerate((3000, 0, 9000, 1)):
            b.set_hp(i, v)
        b.put("flags", 0x80, NIN2)
        b.round((GUARD, GUARD, CURAJA, GUARD))
        got = [b.hp(i) for i in range(4)]
        self.assertTrue(8800 <= got[0] <= 9800, got)
        self.assertEqual((got[1], got[2]), (0, 9999))
        self.assertTrue(5800 <= got[3] <= 6800, got)

    def test_arise_revives_to_9999(self):
        b = Battle(9)
        b.set_hp(NIN2, 0)
        b.put("flags", 0x80, NIN2)
        b.round((GUARD, GUARD, ARISE, GUARD))
        self.assertEqual((b.hp(NIN2), b.z("flags", NIN2)), (9999, 0))
        self.assertEqual(b.z("res", SAG1), 85)
        self.assertIn("ARISE NIN2", b.played())

    def test_her_acts(self):
        for act, lo, hi in (("ACT_BEAM", 3400, 4200), ("ACT_DOUBLE", 7200, 8600)):
            b = Battle(33).round([GUARD] * 4)
            for i in range(4):
                b.put("flags", 0, i)
            b.put("phase", 2 if act == "ACT_DOUBLE" else 0)
            b.foe(S[act])
            lost = {9999 - b.hp(i) for i in range(4)}
            self.assertEqual(len(lost), 1)
            self.assertTrue(lo - 50 <= max(lost) <= hi + 50, (act, lost))
        b = Battle(33).round([GUARD] * 4)
        for i in range(4):
            b.put("flags", 0, i)
        b.foe(S["ACT_LASH"])
        lost = sorted(9999 - b.hp(i) for i in range(4))
        self.assertEqual(lost[:3], [0, 0, 0])
        self.assertTrue(4800 <= lost[3] <= 5650, lost)

    def test_guard_takes_45_percent(self):
        b = Battle(33).round([GUARD] * 4)
        b.put("flags", 0, NIN1)
        b.foe(S["ACT_BEAM"])
        full, part = 9999 - b.hp(NIN1), 9999 - b.hp(NIN2)
        self.assertAlmostEqual(part / full, 0.45, delta=0.01)

    def test_void_drain_takes_mp_from_a_sage(self):
        for seed in (2, 90, 201):
            b = Battle(seed).round([GUARD] * 4)
            for i in range(4):
                b.put("flags", 0, i)
            b.foe(S["ACT_DRAIN"])
            hit = [i for i in range(4) if b.hp(i) < 9999]
            self.assertEqual(len(hit), 1)
            self.assertGreaterEqual(hit[0], SAG1)
            self.assertTrue(4100 <= 9999 - b.hp(hit[0]) <= 4350)
            self.assertEqual(b.z("res", hit[0]), 89)

    def test_mp_never_goes_below_zero(self):
        b = Battle(2).round([GUARD] * 4)
        for i in (SAG1, SAG2):
            b.put("res", 4, i)
            b.put("flags", 0, i)
        b.foe(S["ACT_DRAIN"])
        self.assertEqual({b.z("res", SAG1), b.z("res", SAG2)}, {0, 4})

    def test_low_hp_is_amber_and_fallen_is_dark(self):
        b = Battle()
        b.set_hp(NIN1, 2560)
        b.set_hp(NIN2, 2559)
        b.set_hp(SAG2, 0)
        b.put("flags", 0x80, SAG2)
        b.frames(20)
        color = lambda i: b.ram[0x202 + 4 * cs.HEROES[i][0]] & 3
        self.assertEqual([color(i) for i in range(4)], [0, 3, 1, 2])

    def test_a_sage_without_mp_is_not_stuck(self):
        b = Battle()
        b.put("res", 3, SAG1)
        b.player = director.Player([(FIGHT, FIGHT, BAHAMUT, BAHAMUT)])
        b.until("Resolve", frames=600)
        self.assertEqual([b.z("queued", i) for i in range(4)], [FIGHT, FIGHT, GUARD, BAHAMUT])
        self.assertEqual(b.z("flags", SAG1), 1)

    def test_b_starts_the_round_again(self):
        b = Battle().until("Select").frames(60)
        script = [0x04] * 3 + [0] * 9 + [0x80] * 3 + [0] * 45 + [0x40] * 3
        b.player = lambda c: script.pop(0) if script else 0
        b.frames(50)
        self.assertEqual((b.z("hero"), b.z("queued", NIN1)), (1, THROW))
        b.frames(80)
        self.assertEqual(b.z("hero"), 0)

    def test_everybody_down_is_game_over(self):
        b = Battle(7)
        for i in range(4):
            b.set_hp(i, 100)
        b.round([GUARD] * 4)
        b.until("Forever", frames=3000).frames(200)
        self.assertIn("GAME OVER", b.played())
        self.assertEqual(sum(n.startswith("KO") for n in b.played()), 4)

    def test_without_a_streamer_the_engine_waits(self):
        b = Battle()
        b.frames(200)
        b.streamer.streams = {k: b"" for k in b.streamer.streams}
        silent = len(b.played())
        b.player = director.Player([(FIGHT,) * 4])
        b.frames(300)
        self.assertLessEqual(len(set(b.played()[silent:])), 1)
        self.assertNotEqual(b.z("req"), 0)


class Show(unittest.TestCase):
    """The finished .fm2, played back open loop: rows go in, nothing reads the engine's requests."""

    @classmethod
    def setUpClass(cls):
        if not (director.CUT.exists() and director.EVENTS.exists()):
            raise unittest.SkipTest("run tools/director.py first")
        cls.want = json.loads(director.EVENTS.read_text())
        if cls.want.get("made_from") != director.fingerprint(U, STREAMS):
            raise AssertionError("the movie is older than the sources: run tools/director.py")
        rows = [ace.fm2_to_pads(r) for r in ace.read_fm2(director.CUT)[1]]
        cls.rows = rows[MOVIE.mark["battle"]:]

    def test_the_story(self):
        self.assertEqual(director.missing(self.want["events"]), [])

    def test_pure_input_wins_the_battle(self):
        c = copy.deepcopy(_READY)
        self.assertEqual(c.rows, [])
        rows, n = iter(self.rows), c.nes
        fed = [0]

        def feed(_):
            fed[0] += 1
            return next(rows)

        n.on_frame = feed
        n.writes.clear()
        n.run(lambda n: fed[0] == len(self.rows))
        self.assertEqual(bytes(n.ram), bytes.fromhex(self.want["ram"]))
        self.assertEqual(c.hp(BOSS), 0)
        self.assertEqual(bytes(n.ram[0x300:0x300 + len(CORE["code"])]), CORE["code"], "code was modified")
        self.assertFalse([a for a in n.writes if a >= 0x300])
        self.assertGreater(0x100 + n.low_stack, S["STACK_FLOOR"])

    def test_two_bytes_per_frame(self):
        """Controllers 2 and 4 carry the stream, controller 3 stays free."""
        self.assertEqual({len(r) for r in self.rows}, {4})
        self.assertEqual({r[2] for r in self.rows}, {0})


class Compiler(unittest.TestCase):
    def test_bin_round_trip(self):
        self.assertEqual(cs.read_bin((asm6502.BUILD / "streams.bin").read_bytes()), STREAMS)

    def test_ring_never_runs_dry_or_over(self):
        """A model of the ring that knows nothing about the compiler."""
        for number, data in STREAMS.items():
            preroll, body = data[0], data[2:]
            self.assertEqual(data[1], number)
            have = used = 0
            wait, t, end = preroll, 0, False
            while not end:
                have += 2 if t else 0       # the core stores idle zeros too
                t += 1
                self.assertLessEqual(have - used, cs.RING, NAMES[number])
                if wait:
                    wait -= 1
                    continue
                while True:
                    op = body[used]
                    if op >= 0x80 or op == 0:
                        used += 1
                        wait, end = op & 0x7F if op not in (0, 255) else 0, op == 255
                        break
                    if op in (1, 2, 6):
                        count = body[used + (3 if op == 1 else 2)]
                        head, each = {1: (4, 1), 2: (3, 4), 6: (3, 1)}[op]
                        used += head + each * (1 if count & 0x80 else count)
                    else:
                        used += {3: 6, 4: 4, 5: 3, 7: 1}[op]
                self.assertLessEqual(used, have, f"{NAMES[number]} runs dry")

    def test_nothing_flashes(self):
        """The large areas (background palettes) never flip there and back faster than 3 times a second."""
        for s in choreography.streams().values():
            last = {}
            for t, ops in enumerate(s.frames()):
                for o in ops:
                    if o[0] == 3 and o[1] < 4:
                        last.setdefault(o[1], []).append(t)
            for n, ts in last.items():
                for a, b in zip(ts, ts[6:]):
                    self.assertGreaterEqual(b - a, 60, f"{s.name}, palette {n}: more than 3 flashes a second")

    def test_overlong_packets_are_refused(self):
        s = cs.Stream("too much")
        s.spr(0, [(1, 2, 3, 4)] * 17).spr(17, [(1, 2, 3, 4)] * 17)
        with self.assertRaises(SystemExit):
            s.compile(1)
        with self.assertRaises(ValueError):
            cs.Stream("nothing").tiles(1, 1, [])


if __name__ == "__main__":
    unittest.main()
