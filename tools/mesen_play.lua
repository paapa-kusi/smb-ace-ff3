-- mesen_play.lua - headless Mesen 2: feed controller rows, record pictures and RAM.
-- Driven by tools/mesen.py. It only presses buttons and reads: nothing here writes memory.
--   ACE_ROWS    text file, one "p1 p2" (or "p1 p2 p3 p4": Four Score) in hex per frame, from power-on
--   ACE_PICS    text file, picture frames to keep, one row number per line
--   ACE_OUT     output: 61,440 RGB triples per kept picture
--   ACE_RAM     output: the 2,048 bytes of RAM after each row in ACE_RAMROWS
--   ACE_RAMROWS text file, row numbers
local NAMES = { "right", "left", "down", "up", "start", "select", "b", "a" }

local function numbers(path)
  local set, last = {}, -1
  for line in io.lines(path) do
    local n = tonumber(line)
    if n then set[n] = true; last = math.max(last, n) end
  end
  return set, last
end

local rows = {}
for line in io.lines(os.getenv("ACE_ROWS")) do
  local r = {}
  for v in line:gmatch("%x+") do r[#r + 1] = tonumber(v, 16) end
  rows[#rows + 1] = r
end
local FOUR = #rows[1] == 4
local pics, last_pic = numbers(os.getenv("ACE_PICS"))
local ramrows, last_ram = numbers(os.getenv("ACE_RAMROWS"))
local last = math.max(last_pic, last_ram)
local out = assert(io.open(os.getenv("ACE_OUT"), "wb"))
local ram = assert(io.open(os.getenv("ACE_RAM"), "wb"))
local OFFSET = tonumber(os.getenv("ACE_OFFSET"))

local function pad(v)
  local t = {}
  for i = 1, 8 do t[NAMES[i]] = (v >> (i - 1)) & 1 == 1 end
  return t
end

-- inputPolled fires once per frame at the start of vblank, before the NMI. What is in RAM
-- and on screen at that moment is the result of the previous row.
local row = OFFSET - 1
emu.addEventCallback(function()
  if pics[row] then
    local px, part = emu.getScreenBuffer(), {}
    for i = 1, #px do part[i] = string.pack(">I3", px[i] & 0xFFFFFF) end
    out:write(table.concat(part))
  end
  if ramrows[row] then
    local part = {}
    for a = 0, 2047 do part[a + 1] = string.char(emu.read(a, emu.memType.nesInternalRam)) end
    ram:write(table.concat(part))
  end
  if row >= last then
    out:close(); ram:close(); emu.stop(0)
    return
  end
  row = row + 1
  local r = rows[row + 1] or { 0, 0, 0, 0 }
  -- Mesen 2.1.1 reads (state, anything, port, sub-port), not the three arguments it documents.
  for i = 1, #r do
    if FOUR then emu.setInput(pad(r[i]), 0, 0, i - 1) else emu.setInput(pad(r[i]), 0, i - 1) end
  end
end, emu.eventType.inputPolled)
