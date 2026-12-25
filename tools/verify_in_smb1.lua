-- verify_in_smb1.lua - play the ACE movie on your own SMB1 ROM, then hand you the controller.
--
-- Works in Mesen 2 and FCEUX. It presses buttons and reads RAM; it never writes memory.
-- Emulators that block file access for scripts (Mesen's default) need the copy that
-- tools/encode_ace_inputs.py writes to build/smb1_ace_ff3_boss.lua, which holds the movie.
--
-- Mesen 2: connect two NES controllers and load the script; it resets the console itself.
-- FCEUX:   load the ROM, then File > Lua > New Lua Script Window. It plays the .fm2 for you.
local EMBEDDED = nil
local BATTLE = 4789             -- first row after the payload has arrived

local rows = {}                 -- rows[r + 1] = { controller 1, controller 2 }
if EMBEDDED then
  for a, b in EMBEDDED:gmatch("(%x%x)(%x%x)") do
    rows[#rows + 1] = { tonumber(a, 16), tonumber(b, 16) }
  end
else
  local ORDER = "RLDUTSBA"
  local f = io and (io.open("build/smb1_ace_ff3_boss.fm2") or io.open("../build/smb1_ace_ff3_boss.fm2"))
  if not f then error("movie not readable: use build/smb1_ace_ff3_boss.lua instead of this file") end
  for line in f:lines() do
    local p1, p2 = line:match("^|%d+|([^|]*)|([^|]*)|")
    if p1 then
      local row = {}
      for i, p in ipairs({ p1, p2 }) do
        local v = 0
        for k = 1, #ORDER do
          if p:sub(k, k) == ORDER:sub(k, k) then v = v + 2 ^ (k - 1) end
        end
        row[i] = v
      end
      rows[#rows + 1] = row
    end
  end
  f:close()
end

local function bit(v, i) return math.floor(v / 2 ^ i) % 2 == 1 end

-- The last 640 rows are the engine itself, two bytes each. The engine rewrites up to seven
-- of its bytes (a text buffer) from its first frame on.
local function payload_ok(peek)
  local wrong = 0
  for i = 0, 639 do
    local r = rows[BATTLE - 640 + i + 1]
    if peek(0x300 + 2 * i) ~= r[1] then wrong = wrong + 1 end
    if peek(0x301 + 2 * i) ~= r[2] then wrong = wrong + 1 end
  end
  return wrong <= 7, wrong
end

local function verdict(peek)
  local ok, wrong = payload_ok(peek)
  if ok then return true, "ACE OK - controller 1 is yours" end
  return false, "ACE failed: " .. wrong .. " of 1280 bytes differ"
end

if emu.addEventCallback then
  -- Mesen 2. FM2 row n is PPU frame n, so a power cycle starts over.
  local NAMES = { "right", "left", "down", "up", "start", "select", "b", "a" }
  local function pad(v)
    local t = {}
    for i = 1, 8 do t[NAMES[i]] = bit(v, i - 1) end
    return t
  end
  local peek = function(a) return emu.read(a, emu.memType.nesInternalRam) end
  local message, shown, resets, last = nil, 0, 0, -1
  local running = false
  emu.addEventCallback(function()
    local row = emu.getState()["ppu.frameCount"]
    if row < last then running = false end       -- the console was restarted
    last = row
    if not running then
      if row > 3 then                            -- loaded into a running game: press reset
        if resets < 3 then resets = resets + 1; emu.reset() end
        return
      end
      running = true
    end
    if row < BATTLE then
      emu.setInput(pad(rows[row + 1][1]), 0, 0)
      emu.setInput(pad(rows[row + 1][2]), 0, 1)
    elseif row == BATTLE + 1 then
      local good
      good, message = verdict(peek)
      shown = 180
      emu.log(message)
      if SELFTEST then emu.stop(good and 0 or 1) end
    end
  end, emu.eventType.inputPolled)
  emu.addEventCallback(function()
    if shown > 0 then
      shown = shown - 1
      emu.drawString(8, 228, message, 0xFFFFFF, 0x40000000)
    end
  end, emu.eventType.endFrame)
else
  -- FCEUX plays the .fm2 itself; when the movie ends, its input is live again.
  -- `movie` needs a full path: this script's folder, or ../build next to it.
  local here = debug.getinfo(1, "S").source:match("^@(.*[/\\])") or ""
  local file
  for _, p in ipairs({ here .. "smb1_ace_ff3_boss.fm2", here .. "../build/smb1_ace_ff3_boss.fm2" }) do
    local f = io.open(p)
    if f then f:close(); file = file or p end
  end
  if file then
    movie.play(file, true)
  elseif not movie.active() then
    error("smb1_ace_ff3_boss.fm2 not found: load it with File > Movie > Play Movie first")
  end
  emu.speedmode("maximum")
  while emu.framecount() < BATTLE + 1 do emu.frameadvance() end
  emu.speedmode("normal")
  local _, message = verdict(memory.readbyte)
  print(message)
  for _ = 1, 180 do
    gui.text(8, 220, message)
    emu.frameadvance()
  end
end
