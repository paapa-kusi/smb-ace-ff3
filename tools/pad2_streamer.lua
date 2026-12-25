-- pad2_streamer.lua - play the Cloud of Darkness battle live; this script is controller 2.
--
-- 1. It types the ACE movie (World 1-2 glitch, loader, engine) into your own SMB1 ROM.
-- 2. Then controller 1 is yours. The engine asks for every animation by writing a number to
--    zp_req ($0030); the script answers through $4017, two bytes per frame: one on
--    controller 2, one on controller 4 of a Four Score.
--
-- It presses buttons and reads RAM. It never writes memory.
--
-- movie/pad2_streamer.lua is the finished script, with the movie and the streams inside it. For
-- FCEUX, keep it next to smb1_ace_ff3_director_live.fm2. tools/pad2_streamer.lua is the template;
-- tools/director.py fills it in and writes the copies in build/ and movie/.
--
-- Mesen 2: ./build.ps1 -Play   (or connect a Four Score to port 1 and load the script)
-- FCEUX:   load the ROM, then File > Lua > New Lua Script Window. The movie switches the
--          Four Score on.
--
-- Rewinding and save states work during the battle: the script remembers what it sent when.
local MOVIE = nil               -- four controllers per row, hex
local STREAMS = nil             -- streams.bin, hex
local BATTLE = nil              -- first row after the engine has arrived
local TICK, REQ, ON = 0x00, 0x30, 0x31      -- zp_frame, zp_req, zp_on

local here = debug and debug.getinfo and debug.getinfo(1, "S").source:match("^@(.*[/\\])") or ""
local function find(name)
  for _, dir in ipairs({ "", "build/", "../build/", here, here .. "../build/" }) do
    local f = io and io.open(dir .. name, "rb")
    if f then return f, dir .. name end
  end
end

local function unhex(s)
  local t = {}
  for v in s:gmatch("%x%x") do t[#t + 1] = tonumber(v, 16) end
  return t
end

-- ---- the movie: rows[r * 4 + 1 .. r * 4 + 4]
local rows, movie_path
if MOVIE then
  rows = unhex(MOVIE)
else
  local f
  f, movie_path = find("smb1_ace_ff3_director_live.fm2")
  if not f then error("movie not readable: use movie/pad2_streamer.lua instead of this file") end
  rows = {}
  for line in f:lines() do
    local n = 0
    for pad in (line:match("^|%d+(|.*)") or ""):gmatch("|([RLDUTSBA.][RLDUTSBA.]+)") do
      local v = 0
      for k = 1, 8 do if pad:sub(k, k) ~= "." then v = v + 2 ^ (k - 1) end end
      rows[#rows + 1] = v
      n = n + 1
    end
    if n ~= 0 and n ~= 4 then error("the movie needs four controllers per row") end
  end
  f:close()
end
BATTLE = BATTLE or #rows / 4

-- ---- streams.bin: "CoD2", count, then number, length (low, high), data
local streams = {}
do
  local d
  if STREAMS then
    d = unhex(STREAMS)
  else
    local f = find("streams.bin")
    if not f then error("build/streams.bin not found: run tools/compile_streams.py") end
    local s = f:read("*a")
    f:close()
    d = {}
    for i = 1, #s do d[i] = s:byte(i) end
  end
  local at = 6
  for _ = 1, d[5] do
    local n, len = d[at], d[at + 1] + 256 * d[at + 2]
    local s = {}
    for i = 1, len do s[i] = d[at + 2 + i] end
    streams[n] = s
    at = at + 3 + len
  end
end

-- ---- the streamer: one call per frame, before the engine reads the controllers
local data, pos, tick, one, two = {}, 1, nil, 0, 0
local past = {}                 -- frame -> the state above, for rewinding
local KEEP = 36000              -- ten minutes of it

local function forget()
  data, pos, tick, one, two, past = {}, 1, nil, 0, 0, {}
end

local function recall(frame)    -- the emulator jumped to another frame; true if we know it
  local p = past[frame]
  if p then data, pos, tick, one, two = p[1], p[2], p[3], p[4], p[5] end
  return p ~= nil
end

local function answer(frame, peek)
  past[frame], past[frame - KEEP] = { data, pos, tick, one, two }, nil
  -- The engine counts its frames in zp_frame. If it stands still, a read of $2002 hit the very
  -- moment vblank began, the engine missed it, and the last pair is still waiting to be read.
  if peek(TICK) == tick then return one, two end
  tick, one, two = peek(TICK), 0, 0
  if pos > #data and peek(REQ) ~= 0 and peek(ON) == 0 then
    data, pos = streams[peek(REQ)] or {}, 1
  end
  if pos <= #data then
    one, two, pos = data[pos], data[pos + 1], pos + 2
  end
  return one, two
end

-- The last 640 movie rows are the engine. It overwrites none of it.
local function verdict(peek)
  local wrong = 0
  for i = 0, 639 do
    local r = (BATTLE - 640 + i) * 4
    if peek(0x300 + 2 * i) ~= rows[r + 1] then wrong = wrong + 1 end
    if peek(0x301 + 2 * i) ~= rows[r + 2] then wrong = wrong + 1 end
  end
  if wrong == 0 then return true, "ACE OK - controller 1 is yours" end
  return false, "ACE failed: " .. wrong .. " of 1280 bytes differ"
end

local function bit(v, i) return math.floor(v / 2 ^ i) % 2 == 1 end

if emu.addEventCallback then
  -- Mesen 2. FM2 row n is PPU frame n, so a power cycle starts over.
  local NAMES = { "right", "left", "down", "up", "start", "select", "b", "a" }
  local function press(player, v)
    local t = {}
    for i = 1, 8 do t[NAMES[i]] = bit(v, i - 1) end
    emu.setInput(t, 0, 0, player - 1)            -- 2.1.1: (state, anything, port, sub-port)
  end
  local peek = function(a) return emu.read(a, emu.memType.nesInternalRam) end
  local message, shown, resets, last = nil, 0, 0, -1
  local running = false
  local function say(text) message, shown = text, 300; emu.log(text) end
  emu.addEventCallback(function()
    local row = emu.getState()["ppu.frameCount"]
    if running and row ~= last + 1 then          -- a restart, a rewind or a save state
      if row <= 3 or row >= BATTLE and not recall(row) then running = false end
    end
    last = row
    if not running then
      if row > 3 then                            -- in the middle of a game: press reset
        resets = resets + 1
        if resets <= 3 then emu.reset() end
        if resets == 4 then say("Restart did not work: use Power Cycle") end
        return
      end
      running, resets = true, 0
      forget()
    end
    if row < BATTLE then
      for p = 1, 4 do press(p, rows[row * 4 + p]) end
      return
    end
    if row == BATTLE + 1 then
      local _, text = verdict(peek)
      say(text)
    end
    local a, b = answer(row, peek)
    press(2, a)
    press(4, b)
    if HUMAN then HUMAN(row - BATTLE, press) end -- tests: a scripted player on controller 1
  end, emu.eventType.inputPolled)
  emu.addEventCallback(function()
    if shown > 0 then
      shown = shown - 1
      emu.drawString(8, 228, message, 0xFFFFFF, 0x40000000)
    end
  end, emu.eventType.endFrame)
else
  -- FCEUX plays the movie itself; when it ends, controller 1 is live again.
  local NAMES = { "right", "left", "down", "up", "start", "select", "B", "A" }
  local function press(player, v)
    local t = {}
    for i = 1, 8 do t[NAMES[i]] = bit(v, i - 1) end
    joypad.set(player, t)
  end
  if not movie_path then
    local f
    f, movie_path = find("smb1_ace_ff3_director_live.fm2")
    if f then f:close() end
  end
  if movie_path then
    movie.play(movie_path, true)
  elseif not movie.active() then
    error("smb1_ace_ff3_director_live.fm2 not found: load it with File > Movie > Play Movie first")
  end
  emu.speedmode("maximum")
  while emu.framecount() < BATTLE do emu.frameadvance() end
  emu.speedmode("normal")
  local message, shown, last = nil, 0, emu.framecount() - 1
  while true do
    local frame = emu.framecount()
    if frame ~= last + 1 then recall(frame) end  -- a rewind or a save state
    last = frame
    local a, b = answer(frame, memory.readbyte)
    press(2, a)
    press(4, b)
    if HUMAN then HUMAN(frame - BATTLE, press) end
    emu.frameadvance()
    if not message then
      local _
      _, message = verdict(memory.readbyte)
      shown = 180
      print(message)
    end
    if shown > 0 then shown = shown - 1; gui.text(8, 220, message) end
  end
end
