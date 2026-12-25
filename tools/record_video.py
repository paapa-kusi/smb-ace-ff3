"""Sound for the pictures: turns a finished Mesen run into an MP4 with the emulator's own audio.

The headless test runner cannot save sound, so the same controller rows run a second time in
MesenCore.dll, called directly (Windows only). Both runs must end with identical RAM.
Used by tools/run_and_capture.py; needs ffmpeg on PATH.
"""
from __future__ import annotations

import ctypes as C
import multiprocessing
import shutil
import subprocess
import tempfile
import time
import traceback
import wave
from pathlib import Path

FPS = "39375000/655171"                     # NTSC NES
NES_CONTROLLER, FOUR_SCORE = 6, 15           # ControllerType values
PORT, PORTS, SUBPORT_1A = 992, 12, 3         # sizeof(ControllerConfig), how many, the Four Score's first

LUA = r"""
local D, LAST = "@ROWS@", @LAST@
local N = { "right", "left", "down", "up", "start", "select", "b", "a" }
local function pad(v)
  local t = {}
  for i = 1, 8 do t[N[i]] = (v >> (i - 1)) & 1 == 1 end
  return t
end
local row = 1
emu.addEventCallback(function()
  if row > LAST then return end
  if row == LAST then
    local t = {}
    for a = 0, 2047 do t[a + 1] = string.format("%02x", emu.read(a, emu.memType.nesInternalRam)) end
    emu.log("RAM" .. table.concat(t) .. "END")
  end
  row = row + 1
  if row > LAST then return end
  for p = 0, 3 do
    local at = row * 8 + p * 2 + 1
    emu.setInput(pad(tonumber(D:sub(at, at + 1), 16) or 0), 0, 0, p)     -- see mesen_play.lua
  end
end, emu.eventType.inputPolled)
"""


class NesTail(C.Structure):
    """NesConfig of Mesen 2.1.1 after its twelve controller entries."""
    _fields_ = [
        ("LightDetectionRadius", C.c_uint32), ("AutoConfigureInput", C.c_bool), ("Region", C.c_int32),
        ("fds", C.c_bool * 5), ("vs", C.c_int32 * 2), ("video", C.c_bool * 8), ("overscan", C.c_uint32 * 8),
        ("ConsoleType", C.c_int32), ("flags", C.c_bool * 16),
        ("RandomizeMapperPowerOnState", C.c_bool), ("RandomizeCpuPpuAlignment", C.c_bool),
        ("RamPowerOnState", C.c_int32), ("extraLines", C.c_uint32 * 2), ("apu", C.c_bool * 5),
        ("BreakOnCrash", C.c_bool), ("InputScanline", C.c_int32), ("IsFullColorPalette", C.c_bool),
        ("UserPalette", C.c_uint32 * 512), ("ChannelVolumes", C.c_uint32 * 11), ("EpsmVolume", C.c_uint32),
        ("ChannelPanning", C.c_uint32 * 11), ("stereo", C.c_int32 * 5),
    ]


def record_sound(dll: Path, rom: Path, rows, last: int, wav: Path) -> bytes:
    """Play the rows in Mesen's core, write its sound to wav, return the final RAM."""
    m = C.CDLL(str(dll))
    for n in ("IsRunning", "LoadRom"):
        getattr(m, n).restype = C.c_bool
    m.InitDll()
    # Structs this large are passed and returned by pointer in the x64 calling convention.
    cfg = C.create_string_buffer(65536)
    m.GetNesConfig(cfg)
    t = NesTail.from_buffer(cfg, PORT * PORTS)
    if (t.InputScanline, t.EpsmVolume, t.AutoConfigureInput) != (241, 100, True):
        raise SystemExit("this MesenCore.dll is not version 2.1.1")
    kind = lambda port: C.c_int32.from_buffer(cfg, PORT * port + PORT - 4)
    kind(0).value, kind(1).value = FOUR_SCORE, 0
    for port in range(4):
        kind(SUBPORT_1A + port).value = NES_CONTROLLER
    t.AutoConfigureInput, t.Region, t.RamPowerOnState = False, 1, 1
    t.ChannelVolumes[:] = [100] * 11
    t.ChannelPanning[:] = [100] * 11
    m.SetNesConfig(cfg)
    m.InitializeEmu(str(wav.parent).encode(), None, None, True, True, True, True)
    m.Pause()
    m.SetEmulationFlag(0x10, True)
    m.WaveRecord(str(wav).encode())
    if not m.LoadRom(str(rom.resolve()).encode(), b""):
        raise SystemExit("Mesen could not load the ROM")
    script = LUA.replace("@ROWS@", "".join(bytes(r).hex() for r in rows)).replace("@LAST@", str(last))
    sid = m.LoadScript(b"run", b"", script.encode(), -1)
    m.SetEmulationFlag(0x04, True)
    m.Resume()
    log, end = C.create_string_buffer(100000), time.time() + 600
    while b"END" not in log.value:
        if time.time() > end:
            raise SystemExit("Mesen timed out: " + log.value.decode(errors="replace")[-500:])
        time.sleep(0.05)
        m.GetScriptLog(sid, log, len(log))
    m.WaveStop()                             # a little past the last row; ffmpeg trims it
    m.Pause()
    return bytes.fromhex(log.value.split(b"RAM")[1].split(b"END")[0].decode())


def sound_process(*args) -> None:
    """The core's threads block a normal exit, so it lives in a process that ends itself."""
    code = 1
    try:
        args[-1].with_suffix(".ram").write_bytes(record_sound(*args))
        code = 0
    except BaseException:
        traceback.print_exc()
    C.windll.kernel32.TerminateProcess(C.c_void_p(-1), code)


def record(exe: Path, rom: Path, rows, pictures, first: int, last: int, final_ram: bytes, out: Path) -> None:
    """pictures: one per row from first to last, all the same size. Writes them to `out` with sound."""
    dll = exe.with_name("MesenCore.dll")
    if not dll.exists():
        print(f"no video: {dll} is missing. Open that Mesen once, it unpacks the file itself")
        return
    with tempfile.TemporaryDirectory(prefix="ace_wav_", ignore_cleanup_errors=True) as tmp:
        print("the same run again for its sound ...", flush=True)
        core = Path(tmp) / "MesenCore.dll"
        shutil.copy2(dll, core)
        wav = Path(tmp) / "run.wav"
        child = multiprocessing.Process(target=sound_process, args=(core, rom, rows, last, wav))
        child.start()
        child.join()
        if child.exitcode:
            raise SystemExit("sound recording failed")
        if wav.with_suffix(".ram").read_bytes() != final_ram:
            raise SystemExit("the sound run did not end like the picture run")
        with wave.open(str(wav)) as w:
            print(f"both runs end with identical RAM; sound {w.getnframes() / w.getframerate():.3f} s, "
                  f"needed {(last + 1) * 655171 / 39375000:.3f} s")
        pictures = iter(pictures)
        picture = next(pictures)
        h, w = picture.shape[:2]
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
               "-r", FPS, "-i", "-", "-ss", f"{first * 655171 / 39375000:.6f}", "-i", str(wav),
               "-vf", "scale=iw*2:ih*2:flags=neighbor:out_color_matrix=bt709:out_range=tv,format=yuv420p",
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-c:v", "libx264", "-crf", "20", "-preset", "veryslow", "-tune", "animation", "-c:a", "aac", "-b:a", "96k",
               "-shortest", "-movflags", "+faststart", str(out)]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        while picture is not None:
            ff.stdin.write(picture.tobytes())
            picture = next(pictures, None)
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
    print(f"{out.name}: {(last - first + 1) * 655171 / 39375000:.1f} s, {out.stat().st_size / 1e6:.1f} MB")
