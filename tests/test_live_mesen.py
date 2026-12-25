#!/usr/bin/env python3
"""Live mode end to end: your ROM, Mesen 2, and build/pad2_streamer.lua as controllers 2 and 4.

A scripted human presses controller 1, with other choices than the movie makes. The streamer has
to notice the engine's requests in the console's RAM and answer them in time. The same presses go
through the 6502 model with the Python streamer; both machines must end with the same RAM.

It runs again with random CPU/PPU alignments, as after a real power-on. Some of them make the
engine miss vblanks now and then. And once more with a save state loaded three times in mid-battle.

    python tests/test_live_mesen.py         skipped without a ROM or Mesen
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import asm6502  # noqa: E402
import compile_streams  # noqa: E402
import director as d  # noqa: E402
import mesen  # noqa: E402
import romfile  # noqa: E402

FRAMES = 1500
OPTIONS = argparse.Namespace(rom=None, mesen=None, fetch_mesen=False)
HUMAN = """
local PRESS, OUT, LAST, REWIND = "%s", %r, %d, %s
local n, tick, missed, loads, state, saved, want = -1, nil, 0, 0
function HUMAN(frame, press)            -- fingers follow the picture: one step per engine frame
  local now = emu.read(0, emu.memType.nesInternalRam)
  if now ~= tick then n, tick = n + 1, now else missed = missed + 1 end
  press(1, tonumber(PRESS:sub(n * 2 + 1, n * 2 + 2), 16) or 0)
  if REWIND and n == 400 and not state then want = "save" end
  if REWIND and n == 700 and loads < 3 then want, loads = "load", loads + 1 end
  if n == LAST then
    local f, t = io.open(OUT, "wb"), {}
    for a = 0, 2047 do t[a + 1] = string.char(emu.read(a, emu.memType.nesInternalRam)) end
    f:write(table.concat(t), string.char(missed %% 256, missed // 256, loads))
    f:close()
    emu.stop(0)
  end
end
if REWIND then
  emu.addMemoryCallback(function()      -- save states only work from here
    if want == "save" then state, saved = emu.createSavestate(), { n, tick, missed } end
    if want == "load" then emu.loadSavestate(state); n, tick, missed = saved[1], saved[2], saved[3] end
    want = nil
  end, emu.callbackType.exec, 0x300, 0x7FF)
end
"""


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.rom, cls.exe = romfile.load(OPTIONS.rom).path, mesen.find(OPTIONS.mesen, OPTIONS.fetch_mesen)
        except SystemExit as e:
            raise unittest.SkipTest(str(e))
        units, streams = asm6502.build(verbose=False), compile_streams.build(verbose=False)
        cls.movie = d.build_movie(units)
        c = cls.model = d.Console(units, streams, cls.movie)
        c.player = d.Player([(d.THROW, d.GUARD, d.FLARE, d.BAHAMUT)], seed=99)
        c.frames(FRAMES)

    def play(self, rewind=False, **settings):
        """-> (how the RAM differs from the model's, vblanks missed, save states loaded)"""
        c = self.model
        self.assertGreater(len(c.streamer.log), 12)
        with tempfile.TemporaryDirectory(prefix="ace_live_") as tmp:
            tmp = Path(tmp)
            shutil.copy2(self.exe, tmp / self.exe.name)
            (tmp / "settings.json").write_text('{"Debug": {"ScriptWindow": {"AllowIoOsAccess": true}}}')
            out = tmp / "ram.bin"
            presses = bytes(r[0] for r in c.rows).hex()
            d.write_lua(tmp / "streamer.lua", self.movie)
            human = HUMAN % (presses, "@OUT@", len(c.rows) - 1, "true" if rewind else "false")
            (tmp / "live.lua").write_text(human.replace("'@OUT@'", f'"{out.as_posix()}"')
                                          + (tmp / "streamer.lua").read_text(encoding="utf-8"), encoding="utf-8")
            flags = [f"--{k}={v}" for k, v in (mesen.FOUR_SCORE | settings).items()]
            r = subprocess.run([str(tmp / self.exe.name), "--testrunner", "--timeout=300", *flags,
                                str(tmp / "live.lua"), str(self.rom.resolve())], timeout=330,
                               env=dict(os.environ), capture_output=True, text=True)
            self.assertTrue(out.exists(), f"the script did not reach its last frame: {r.stdout[-500:]}")
            data = out.read_bytes()
        return d.differences(bytes(c.nes.ram), data[:2048]), data[2048] | data[2049] << 8, data[2050]

    def test_streamer_answers_a_human(self):
        self.assertEqual(self.play(), ([], 0, 0))

    def test_any_alignment(self):
        missed = []
        for _ in range(6):
            differ, n, _ = self.play(**{"nes.randomizeCpuPpuAlignment": "true"})
            missed.append(n)
            self.assertEqual(differ, [], f"after {n} missed vblanks")
        print(f"\nvblanks missed at six random alignments: {missed}")

    def test_save_states(self):
        self.assertEqual(self.play(rewind=True), ([], 0, 3))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rom")
    p.add_argument("--mesen")
    p.add_argument("--fetch-mesen", action="store_true")
    OPTIONS, rest = p.parse_known_args()
    unittest.main(argv=[sys.argv[0], *rest])
