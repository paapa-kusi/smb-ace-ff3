<div align="center">

# SUPER MARIO BROS. → FINAL FANTASY III

**A boss fight typed into an unmodified *Super Mario Bros.* through the controller ports**

![Left: a glitch in World 1-2 turns the game into a three-phase Final Fantasy III boss fight. Right: the buttons held on each controller, frame by frame](assets/demo.gif)

### [▶ Watch the whole run with sound](assets/full_run_directors_cut.mp4)

3 min 49 s, uncut, with every button on screen

[Play it](#play-it) · [How it gets in](#how-it-gets-in) · [How it streams](#how-it-streams) · [The battle](#the-battle) · [Tests](#what-has-been-tested) · [Credits](#credits)

</div>

| 0 | 1,275 | 2 | 16,670 | 13,767 |
| :---: | :---: | :---: | :---: | :---: |
| bytes patched | bytes of battle engine | bytes per frame while she fights | bytes sent through the pads | frames of button presses |

Mario runs into a glitch in World 1-2, and the game starts to execute controller input as code.
That input installs a battle engine. From then on controller 1 gives the commands, and two more
controllers stream every animation, live, while the fight runs.

Nothing is patched and nothing is poked into memory. The graphics are SMB1's own tiles with other
palettes. The recordings are Mesen 2 playing a plain `.fm2` input movie from power-on.

## Reading the input display

Each lit cell is a button that is really held in that frame. One row is one frame, the newest on
top; the columns are A, B, Select, Start, Up, Down, Left, Right.

| | Pad 1 | Pad 2 | Pad 4 |
| --- | --- | --- | --- |
| **Mario runs** | ordinary play | untouched | not used |
| **The loader** | a 6502 opcode | its address | not used |
| **Screen and engine** | program bytes | program bytes | not used |
| **The battle** | the commands | animation bytes | animation bytes |

And this is the entire movie, all 13,767 frames from left to right and top to bottom. Every pixel
column is one frame, and every spell is a block of its own:

![A map of all buttons: sparse orange lines while Mario runs, then dense blocks while the engine is typed, then a blue and violet block for every animation](assets/input_map.png)

## Gallery

| Bahamut's MEGA FLARE | Particle Beam | She dissolves row by row |
| :---: | :---: | :---: |
| ![Bahamut breathes fire at the Cloud of Darkness in a darkened arena](assets/bahamut.png) | ![A violet beam with a white heart crosses the screen](assets/particle_beam.png) | ![The upper half of the boss has turned to noise and vanished](assets/boss_death.png) |

> [!WARNING]
> **Photosensitivity:** the screen shakes, and the input display flickers quickly. In the battle
> itself nothing flashes the full screen, and large areas change colour at most three times per
> second. That was checked by a script, not by a certified tool.

## Play it

You need your own dump of *Super Mario Bros. (World)*: NROM, 40,976 bytes, SHA-1 of PRG+CHR
`facee9c577a5262dbe33ac4930bb0b58c8c037f7`. There is no ROM here, and Git ignores ROM files.

**In FCEUX, right away.** The finished files are in [`movie/`](movie):

- **Watch:** File > Movie > Play Movie, `smb1_ace_ff3_director_cut.fm2`. No script involved.
- **Fight her yourself:** File > Lua > New Lua Script Window, `pad2_streamer.lua`. Keep it next to
  `smb1_ace_ff3_director_live.fm2`.

**In Mesen 2.** Put your dump in `roms/`, install Python 3.10 or newer and
`pip install pillow numpy`, then:

```powershell
./build.ps1 -Play -FetchMesen     # Windows; downloads the official Mesen 2.1.1 into .tools/
make play MESEN=path/to/Mesen     # elsewhere
```

If Windows refuses to run the script, first type `Set-ExecutionPolicy -Scope Process Bypass`.

The engine takes about 85 seconds to get in; fast forward works. Then **up/down** choose, **A**
confirms, **B** starts the round's commands over. With the Mesen copy in `.tools/` the keys are
the arrows, S for A and A for B. Rewinding and save states work during the battle.

**Build everything.** `./build.ps1` or `make` assembles, tests, checks the ROM and records all
the pictures on this page. `./build.ps1 -NoCapture` or `make test` needs no ROM and no emulator.
The video also needs Windows, ffmpeg, and a Mesen that has been opened once, for example with `-Play`.

## How it gets in

The way in is not mine. It is **Mikola Lysenko's** World 1-2 run from
[ratnes](https://github.com/mikolalysenko/ratnes), which jumps to the ending of SMB1. This
project uses its first 3,450 frames unchanged and puts a different program after them.

1. **The glitch.** The run corrupts memory in World 1-2 and leaves `OperMode_Task` (`$0772`) at
   6, one past the end of the game's jump table. The game then jumps to `$06FC` every frame.
2. **The controllers are the code.** `$06FC` and `$06FD` are where SMB1 stores the two pads.
   Pad 1 is an opcode, pad 2 is an address, and the next byte is always 0. Holding
   A+Up+Down+Right on pad 1 and A on pad 2 is `STA $0080`. The code after it returns safely, so
   this gives one instruction per frame.
3. **Stage 0: 443 frames.** `A`, `X` and `Y` always hold `$06`, `$FF` and `$0E` there. Stores
   plus `INC`, `DEC`, `ASL` and `LSR` build any byte, so this types a 70-byte loader into zero
   page and jumps to it. SMB1 drops Start and Select when they are held for two frames, and the
   encoder orders the instructions around that.
4. **Stage 1: about 1,150 frames.** The loader reads both pads once per frame, two bytes at a
   time, timed by the sprite-0 hit. It first loads a program that paints the screen, then the
   battle engine on top of it.

## How it streams

The console has 2 KB of RAM, and the engine gets 1,280 bytes of it. All the animations together
are 20 KB. So the engine keeps only the rules; the show stays outside and arrives when needed.

```mermaid
flowchart LR
    human["Controller 1<br/><b>human</b> or recorded"]
    streamer["Controllers 2 + 4<br/><b>streamer</b>: Lua script,<br/>or frames of the .fm2"]
    subgraph nes["NES, 2 KB RAM, unmodified SMB1 cartridge"]
        core["Resident core, $0300-$07FA<br/>rules, menu, HP and MP, phases, music"]
        ring["96-byte ring at $0100"]
        ppu["PPU and APU<br/>SMB1's CHR-ROM tiles"]
    end
    human -- "$4016, one byte per frame" --> core
    core -- "request: zp_req = animation number" --> streamer
    streamer -- "$4017, two bytes per frame" --> ring
    ring -- "finished packets, in vblank" --> ppu
    core -- "status line, sprites" --> ppu
```

1. When something should happen on screen, the core writes one byte to `zp_req` (`$0030`): which
   animation, and for whom.
2. The streamer answers with a header (how long to buffer, and the same number back), then data.
3. The core stores two bytes per frame and runs each frame's packets during vertical blank.
4. A cue inside the stream tells the core when the blow lands. The core then takes off the HP and
   prints the number.

In the pure movie nobody listens: the same answers are already in the `.fm2`, on the right frames.

| Packet | Meaning |
| --- | --- |
| `01 hi lo n tiles…` | background tiles, across or down |
| `02 first n (y tile attr x)…` | sprites |
| `03 number c0 c1 c2 c3` | one palette |
| `04 x y noise` | shake the screen, with a noise |
| `05 register value` | one sound register |
| `06 first n velocity…` | give sprites a speed; the core moves them from then on |
| `07` | cue: the blow lands |
| `00`, `80+n` | end of frame, then n idle frames |
| `FF` | end of animation |

The animations are Python functions in `tools/choreography.py`. `tools/compile_streams.py` turns
them into bytes and works like a video encoder: it finds the shortest start-up delay with which no
packet is ever late, inserts pauses where nothing moves, and refuses anything that does not fit
into vertical blank.

### Limits and trade-offs

- **Two bytes per frame, not a bulk transfer.** An `.fm2` holds one value per controller per
  frame, so reading `$4017` in a loop would only return the same byte again. The stream uses a
  Four Score, Nintendo's own four-player adapter, which puts controllers 2 and 4 on `$4017`. That
  is why packets carry velocities and runs instead of full pictures.
- **Not every power-on fits the pure movie.** The engine has to poll `$2002` for vertical blank,
  because the NMI vector is in ROM and leads back into SMB1. If a read hits the exact moment
  vertical blank begins, the NES hides the flag and the engine loses a frame. That depends on how
  CPU and PPU happen to line up at power-on. The movie matches the alignment that Mesen and FCEUX
  use by default. In live mode the streamer notices a lost frame and sends the pair again.
- **Details of the rules.** Wounded heroes turn amber below 2,560 HP. A hero who cannot pay for a
  command guards instead. DARK LASH looks the same in every phase apart from its colours.

## The battle

| Party | Command | Effect |
| --- | --- | --- |
| Ninjas: 9,999 HP, 8 shurikens | FIGHT | 5,983-7,391, halved by the barrier |
| | THROW | 9,999, ignores the barrier, 1 shuriken |
| | GUARD | takes 55% less damage this round |
| Sages: 9,999 HP, 99 MP | CURAJA | heals everyone standing by 5,888 or 6,400, 8 MP |
| | ARISE | revives one fallen hero to 9,999, 14 MP |
| | FLARE | 8,543-8,671, breaks the barrier, 12 MP |
| | BAHAMUT | 9,999, breaks the barrier, 18 MP |

The Cloud of Darkness has 160,000 HP in three bars and acts twice each round.

| Phase | HP | Her rounds |
| --- | --- | --- |
| 1 | 60,000 | PARTICLE BEAM (3,423-4,063 to everyone) and DARK LASH (4,959-5,599 to one) |
| 2: THE VOID CONDENSES! | 55,000 | VOID BARRIER and VOID DRAIN (4,191-4,319 and 10 MP), then beam and lash, then beam and drain |
| 3: ANNIHILATION PROTOCOL! | 45,000 | CHARGING HYPER-VOID! and lash, then DOUBLE PARTICLE BEAM! (7,263-8,415 to everyone) and lash |

A charge is the warning to pick GUARD or CURAJA in the next round.

When she falls, the battle music stops, she dissolves, and the party gets the *Final Fantasy*
victory fanfare on the two pulse channels and the triangle. The engine has no room for another
tune, so the notes come through controllers 2 and 4 like everything else.

<details>
<summary><b>Memory map: 2 KB for everything</b></summary>

```
$0000 ┌──────────────────────────────┐
      │ battle state, handshake      │  HP, MP, cursor, phase, zp_req
$004E ├──────────────────────────────┤
      │ tables: music, damage        │
$0080 ├──────────────────────────────┤
      │ loader, later velocities     │  one byte per sprite
$00CA ├──────────────────────────────┤
      │ tables: prices, HP bars, acts│
$0100 ├──────────────────────────────┤
      │ stream ring (96 bytes)       │  filled from $4017
$0160 ├──────────────────────────────┤
      │ three routines (137 bytes)   │
$01E9 ├──────────────────────────────┤
      │ hardware stack (23 bytes)    │
$0200 ├──────────────────────────────┤
      │ OAM shadow (sprites)         │  copied to the PPU every frame
$0300 ├──────────────────────────────┤
      │ ff3_director_core.bin        │  1,275 of 1,280 bytes
      │ $0300-$06BF: the painter     │  runs first, then is overwritten
$0800 └──────────────────────────────┘
```

The build fails if the core passes 1,280 bytes. Some helpers and tables live outside it, in RAM
that nothing else uses; the painter puts them there. The interrupt that would run SMB1 stays off.

</details>

<details>
<summary><b>Graphics: only what the cartridge has</b></summary>

SMB1's tiles are in ROM and cannot be changed. Everything is a palette swap or a rearrangement.

| On screen | SMB1 tiles |
| --- | --- |
| Cloud of Darkness | sky clouds and a dome in violet, crimson in phase 3 |
| Void around her, and her end | noise-like tiles |
| Her figure | the Princess, recoloured |
| Tentacles | Bowser's head on a chain of fireballs |
| Ninjas, Sages | big Mario, Toad |
| Bahamut | Bowser with a wing of triangles |
| Shuriken | Starman |
| Barrier, FLARE, sparkles | orbs, fireballs, coins and small rings |
| Impacts | the firework burst |
| Beams and the pillar of light | solid tiles in three shades |

`tools/verify_chr_tiles.py` checks each named tile in `src/smb1_chr_map.inc` against your ROM by
CRC-32 and draws both pattern tables with their numbers to `build/smb1_chr_sheet.png`. A test
checks that the animations use no other tile.

</details>

## What has been tested

| | Result |
| --- | --- |
| Mesen 2.1.1, pure movie | Full run to victory; all 1,275 bytes arrive; the final RAM equals the 6502 model's |
| Mesen 2.1.1, live | A scripted player; RAM equal to the model's, also at random CPU/PPU alignments with about 100 lost frames, and after loading save states |
| FCEUX 2.8.1 | Pure movie to victory and live mode; both end with the model's RAM |
| The core, headless | Every packet and every animation on a strict 6502 that faults on stray access; noise on the controllers never writes outside the buffers |
| A real console | Not tested. The movie needs the right power-on alignment, see above |

"RAM equal" leaves out `$01E9-$01FF`: unused stack bytes and leftovers from SMB1.

### No ROM in this repository

```
$ git ls-files | grep -iE '\.(nes|fds|rom)$'          # prints nothing
$ git check-ignore -v roms/smb1.nes build/ .tools/
.gitignore:7:roms/    roms/smb1.nes
.gitignore:10:build/    build/
.gitignore:15:.tools/    .tools/
```

<details>
<summary><b>Files</b></summary>

| | |
| --- | --- |
| `src/ff3_director_core.asm` | the resident engine |
| `src/ff3_director_screen.asm` | paints the screen and fills the tables |
| `src/stage1_loader.asm` | reads the payload from the controllers |
| `src/ff3_director_ram.inc`, `src/ff3_director_tables.inc`, `src/smb1_chr_map.inc` | RAM map, tables, tile numbers |
| `tools/choreography.py`, `tools/compile_streams.py` | the animations, and their compiler |
| `tools/director.py` | plays the battle in the 6502 model and writes the movies |
| `tools/pad2_streamer.lua` | live mode for Mesen and FCEUX |
| `tools/run_and_capture.py`, `tools/record_video.py` | run it in Mesen, record the pictures and the video (Windows and ffmpeg) |
| `tools/input_display.py` | the input display and the map of the movie |
| `movie/` | the finished input movies and the live script |
| `tools/asm6502.py` | assembler, standard library only; `--crosscheck` compares it with ca65 |
| `tools/encode_ace_inputs.py` | payload to controller input |
| `tools/nes6502.py`, `tests/` | the strict 6502 and the tests |
| `src/ff3_boss.asm`, `src/ff3_screen.asm`, `src/ff3_ram.inc` | the first version: one phase, no streaming, still built and tested |

In the animation at the top, typing the engine is sped up from 27 seconds to about two, and parts
of the battle are cut. A change to the core or the choreography changes the timing, and with it
the battle's random numbers; `tools/director.py` then looks for another battle that the party
wins and that shows every scene.

</details>

## Credits

- **Mikola Lysenko** and [ratnes](https://github.com/mikolalysenko/ratnes) (MIT) for the World
  1-2 code execution. `third_party/ratnes/` holds the movie and its MIT license.
- **HappyLee**, whose [TASVideos run #1715](https://tasvideos.org/1715M) is the route through
  World 1-1, and **MrWint** for [smb-opt](https://github.com/MrWint/smb-opt); both are credited
  in the notes of ratnes' run, which also mention an unidentified contributor.
- **Kan18** for the [write-up](https://github.com/Kan18/smb1) of SMB1's memory corruption, and
  the wider SMB1 glitch and ACE community.
- **Sour** for Mesen, and the FCEUX team.

The code in this repository is under the [MIT license](LICENSE). This is a fan project. It is not
affiliated with Nintendo or Square Enix, whose games and characters belong to them.
