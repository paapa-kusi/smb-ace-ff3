; ff3_director_ram.inc - registers, RAM map and stream numbers of the Director's Cut.

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
APU       = $4000
SQ1_VOL   = $4000
SQ1_SWEEP = $4001
SQ1_LO    = $4002
SQ1_HI    = $4003
TRI_CTRL  = $4008
TRI_LO    = $400A
TRI_HI    = $400B
NOISE_VOL = $400C
NOISE_LO  = $400E
NOISE_HI  = $400F
OAMDMA    = $4014
SND_CHN   = $4015
JOY1      = $4016               ; the human
JOY2      = $4017               ; the streamer: 16 bits per frame through a Four Score
OAM       = $0200

; ---- $00-$4D: state ------------------------------------------------------------------------
zp_frame        = $00
zp_rng          = $01
zp_joy_curr     = $02
zp_joy_pressed  = $03
zp_hero         = $05           ; whose turn it is
zp_cursor       = $06
zp_queued       = $07           ; [4]
zp_flags        = $0B           ; [4] bit 0 = guarding, bit 7 = fallen
zp_barrier      = $0F
zp_phase        = $10           ; 0, 1, 2; 3 = beaten
zp_script       = $11           ; which pair of acts is next, see Acts in ff3_director_tables.inc
zp_timer        = $12
zp_music_pos    = $13
zp_music_tick   = $14
zp_cmd          = $16
zp_num          = $17           ; [2]
zp_tmp          = $19
zp_hud          = $1A           ; status line drawn next: 0-3 heroes, 4 boss, 5 zp_dmg
zp_items        = $1B           ; how many of them take turns: 5, or 6 to show a number
zp_bob          = $1C
zp_target       = $1D
zp_lead         = $1E           ; blank until the first digit that is not zero
zp_run          = $04           ; bit 7: one value for the whole run
zp_len          = $1F
ZCODE           = $20           ; to $2F: Get

; The handshake: the core writes zp_req, the streamer answers with (preroll, zp_req).
zp_req          = $30           ; 0 = no stream wanted, else the stream's number
zp_on           = $31           ; 1 = bytes are arriving
zp_wait         = $32           ; frames until the next packet
zp_cue          = $33           ; set by the stream when the blow lands
zp_head         = $34           ; ring: next byte to write
zp_tail         = $35           ; ring: last byte read
zp_in           = $36           ; [2] this frame's two bytes from $4017
BobV            = $38           ; [6] table

zp_hp_lo        = $3E           ; [6] heroes 0-3, boss 4, 5 = the number being dealt
zp_hp_hi        = $44           ; [6]
zp_res          = $4A           ; [4] shurikens for ninjas, MP for sages
STATE_END       = $4E
BOSS            = 4
zp_dmg_lo       = zp_hp_lo+5
zp_dmg_hi       = zp_hp_hi+5

; $80-$C9 holds the stage 1 loader until the engine is in; then it is the velocity table.
LOADER          = $80
load_end        = $C6
VEL             = $80           ; [64] per OAM entry: high nibble dy, low nibble dx, each + 8; 0 = still
SPRITES         = 64
zp_buf          = $C0           ; [8] status line; cleared together with VEL
zp_shake_x      = $C8
zp_shake_y      = $C9

ZTABLES         = $CA           ; to $FF: tables
RING            = $0100         ; [96] stream buffer
RING_LEN        = 96
STABLES         = $0160         ; three routines; the stack lives above them
STACK_FLOOR     = $01EC

; ---- OAM entries: fixed for the whole battle --------------------------------------------------
S_FX    = 0                     ; 17 for the streams (entry 0 also gives the loader its hit)
S_CURSOR = 17
S_NIN1  = 18
S_NIN2  = 26
S_SAG1  = 34
S_SAG2  = 40
S_HEAD1 = 46                    ; Bowser's head, then two chain links
S_HEAD2 = 52
S_LADY  = 58
OFF     = $F0

; Streams. zp_req is who * 32 + number + 1, or $80 + a mask of the fallen for the cheer.
CMD_FIGHT   = 0                 ; who = ninja
CMD_THROW   = 1                 ; who = ninja
CMD_GUARD   = 2
CMD_CURAJA  = 4                 ; who = sage
CMD_ARISE   = 5                 ; who = the fallen hero
CMD_FLARE   = 6                 ; who = phase
CMD_BAHAMUT = 7                 ; who = phase
ACT_BEAM    = 8                 ; who = phase
ACT_DOUBLE  = 9
ACT_LASH    = 10                ; who = target
ACT_DRAIN   = 11                ; who = target
AN_BARRIER  = 12
AN_CHARGE   = 13
AN_BREAK    = 14
AN_PHASE    = 15                ; who = the new phase
AN_KO       = 16                ; who = the fallen hero
AN_DEATH    = 17
AN_ROUND    = 18                ; who = phase
AN_GAMEOVER = 19
AN_OUT      = 20                ; who = hero: one step forward
AN_BACK     = 21                ; who = hero
AN_MENU     = 22                ; who = hero: one step forward, and the menu
AN_CHEER    = $80
