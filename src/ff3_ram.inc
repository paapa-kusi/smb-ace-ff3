; ff3_ram.inc - hardware registers and the RAM map shared by every stage.

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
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
JOY1      = $4016
OAM       = $0200
PAYLOAD   = $0300               ; both overlays load and start here

; ---- $00-$7F: battle engine ---------------------------------------------------------------
zp_frame_lo     = $00
zp_rng_seed     = $01
zp_joy_curr     = $02
zp_joy_pressed  = $03
zp_game_state   = $04           ; ST_*
zp_active_hero  = $05           ; 0-3; 4 = nobody
zp_cursor_pos   = $06
zp_queued_cmd   = $07           ; [4] CMD_*
zp_hero_flags   = $0B           ; [4] bit 0 = guarding
zp_boss_flags   = $0F           ; bit 0 barrier, bit 1 charging, bit 7 phase 3
zp_boss_count   = $10           ; phase 2: rounds until the next barrier
zp_anim_timer   = $11
zp_shake_timer  = $12
zp_flash_timer  = $13
zp_flash_color  = $14
zp_music_pos    = $15
zp_music_bar    = $16           ; 0, or where the fanfare starts in Arp
zp_cmd          = $17           ; action being performed
zp_dmg          = $18           ; [2]
zp_num          = $1A           ; [2]
zp_digit        = $1C
zp_part         = $1D
zp_row          = $1E
zp_str          = $1F

OBJS  = 14                      ; moving objects: five parallel tables
zp_obj_x      = $20
zp_obj_y      = $2E
zp_obj_tile   = $3C
zp_obj_attr   = $4A             ; OAM attribute; SYM = mirror the right column
zp_obj_parts  = $58             ; number of 8x8 sprites, two per row
zp_hp_lo      = $66             ; [5] heroes 0-3, boss 4
zp_hp_hi      = $6B             ; [5]
zp_hero_res   = $70             ; [4] shurikens for ninjas, MP for sages
BOSS  = 4                       ; her index in zp_hp_* and (flags)

O_HEAD1 = 4
O_HEAD2 = 5
O_CHAIN1 = 6
O_CHAIN2 = 7
O_STAR1 = 11
O_STAR2 = 12
O_CURSOR = 13
SYM  = $04
FLIP = $40
OFF  = $F0                      ; a y below the picture

; ---- $80-$C9: stage 1 loader ------------------------------------------------------------------
LOADER   = $80
load_end = $C6                  ; page after the last one to load
load_ptr = $C8                  ; [2]

ST_SELECT   = 0
ST_RESOLVE  = 2
ST_VICTORY  = 3
ST_GAMEOVER = 4

; actions: 0-7 can be picked in a menu, the rest are hers
CMD_FIGHT = 0
CMD_THROW = 1
CMD_GUARD = 2
CMD_CURAJA = 4
CMD_ARISE = 5
CMD_FLARE = 6
CMD_BAHAMUT = 7
ACT_BEAM = 8
ACT_LASH = 9
ACT_DOUBLE = 10
ACT_BARRIER = 11
ACT_CHARGE = 12
