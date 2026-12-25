; ff3_boss.asm - the battle with the Cloud of Darkness, in the 1,280 bytes at $0300-$07FF.
;
; Runs on an unmodified Super Mario Bros. cartridge after the ACE. It never calls the
; cartridge's program: everything on screen and in the speaker comes from here, drawn with
; SMB1's fixed CHR-ROM tiles. ff3_screen.asm has already painted the static screen and
; filled the tables in zero page.
;
; NMI stays off, because its vector is in ROM and points at SMB1. `Frame` finds vblank by
; polling $2002, and the battle is straight-line code that calls Frame whenever time passes.

.include "ff3_ram.inc"
.include "smb1_chr_map.inc"

; ---- choose commands -------------------------------------------------------------------------
Round:
        ldx #0
        stx zp_game_state       ; ST_SELECT
        stx zp_active_hero
        stx zp_hero_flags
        stx zp_hero_flags+1
        ldx #sCloud-Str
        jsr Banner
Select:
        ldx zp_active_hero
        cpx #4
        bcs Resolve
        jsr Alive
        beq NextHero
        lda #3
        sta zp_cursor_pos
@menu:  jsr Frame               ; one menu line per vblank
        ldy zp_cursor_pos
        lda #3
        jsr SetRow
        jsr MenuCmd
        ldx ActStr,y
        ldy #8
        jsr PrintStr
        dec zp_cursor_pos
        bpl @menu
        lda #0
@move:  and #3
        sta zp_cursor_pos
        tax
        asl a
        asl a
        asl a
        asl a
        adc #159
        sta zp_obj_y+O_CURSOR
        jsr Sfx
@wait:  jsr Frame
        lda zp_joy_pressed
        asl a
        bcs @pick               ; A
        bmi Round               ; B: start over with the first hero
        and #$18                ; up, down
        beq @wait
        and #$08
        lsr a
        lsr a                   ; 0 or 2
        adc zp_cursor_pos
        sbc #0                  ; carry is clear: minus 1
        jmp @move

@pick:  jsr MenuCmd
        ldx zp_active_hero
        lda zp_hero_res,x
        cmp Cost,y
        bcc @wait               ; cannot pay
        sty zp_queued_cmd,x
        cpy #CMD_GUARD
        bne NextHero
        inc zp_hero_flags,x
NextHero:
        inc zp_active_hero
        bne Select

; ---- the party acts ------------------------------------------------------------------------------
Resolve:
        lda #OFF
        sta zp_obj_y+O_CURSOR
        lda #ST_RESOLVE
        sta zp_game_state
        ldx #0
Act:
        stx zp_active_hero
        jsr Alive
        beq NextAct
        ldy zp_queued_cmd,x
        lda zp_hero_res,x
        sec
        sbc Cost,y
        sta zp_hero_res,x
        jsr Perform
        ldx zp_active_hero
        lda zp_cmd
        lsr a
        beq Ninja               ; FIGHT, THROW
        lsr a
        beq NextAct             ; GUARD
        bcc Restore             ; CURAJA, ARISE
        lsr zp_boss_flags       ; FLARE, BAHAMUT break the barrier
        asl zp_boss_flags
Strike: lda zp_boss_flags
        lsr a                   ; carry = the barrier halves this
Blow:   ldx #BOSS
        jsr HurtFull
        jsr ShowDmg
        ldx #BOSS
        jsr Alive
        beq Victory
NextAct:
        ldx zp_active_hero
        inx
        cpx #4
        bcc Act
        jmp Boss

Ninja:
        bcc Strike
        lda zp_obj_y,x          ; THROW: the shuriken flies
        adc #7
        sta zp_obj_y+O_STAR1
        adc #8
        sta zp_obj_y+O_STAR2
        lda #172
@fly:   sta zp_obj_x+O_STAR1
        sta zp_obj_x+O_STAR2
        jsr Frame
        lda zp_obj_x+O_STAR1
        sbc #4
        cmp #70
        bcs @fly
        lda #OFF
        sta zp_obj_y+O_STAR1
        sta zp_obj_y+O_STAR2
        bcc Blow                ; carry is clear: past the barrier

Restore:
        ldx #3                  ; CURAJA heals who stands, ARISE raises who does not
@hero:  jsr Alive
        cmp #1                  ; carry = standing
        lda #0
        rol a
        eor zp_cmd
        lsr a
        bcc @next
        clc
        lda zp_hp_lo,x
        adc zp_dmg
        sta zp_hp_lo,x
        lda zp_hp_hi,x
        adc zp_dmg+1
        cmp #>9999
        bcc @under
        lda #<9999
        sta zp_hp_lo,x
        lda #>9999
@under: sta zp_hp_hi,x
        lda zp_obj_attr,x
        and #$FD                ; own colours again
        sta zp_obj_attr,x
        lda zp_cmd
        lsr a
        bcs @done               ; ARISE raises one
@next:  dex
        bpl @hero
@done:  ldx #sHeal-Str
        jsr ShowNum
        beq NextAct

; ---- the end -----------------------------------------------------------------------------------------------
Survivors:                      ; returns only while somebody stands
        ldx #3
@hero:  jsr Alive
        bne @ok
        dex
        bpl @hero
        lda #ST_GAMEOVER
        ldx #sOver-Str
        bne End
@ok:    rts
Victory:
        lda #$10
        sta zp_music_bar        ; fanfare
        lda #ST_VICTORY
        ldx #sVictory-Str
End:
        sta zp_game_state
        jsr Banner
@loop:  jsr Frame
        bne @loop               ; always: Frame ends on a non-zero store

; ---- Cloud of Darkness acts twice --------------------------------------------------------------------
Boss:
        stx zp_active_hero      ; everybody steps back
        ldy #ACT_BEAM
        lda zp_hp_hi+BOSS
        bmi Fire                ; phase 1: $8000 and up
        cmp #$40
        bcc @three
        dec zp_boss_count       ; phase 2: a barrier every third round
        bne Fire
        lda #3
        sta zp_boss_count
        lsr zp_boss_flags
        sec
        rol zp_boss_flags
        ldy #ACT_BARRIER
        bne @say
@three: ldy #ACT_DOUBLE         ; phase 3: charge, then fire
        lda zp_boss_flags
        ora #$80
        eor #$02
        sta zp_boss_flags
        and #$02
        beq Fire
        ldy #ACT_CHARGE
@say:   jsr Perform
        beq Lash
Fire:
        jsr Perform
        lda #$14                ; the whole screen pulses violet and shakes
        sta zp_flash_color
        lda #48                 ; three flashes, under one second
        sta zp_flash_timer
        sta zp_shake_timer
        jsr Wait
        ldx #3
@all:   jsr Hurt
        dex
        bpl @all
        jsr ShowDmg
        jsr Survivors
Lash:
        ldy #ACT_LASH
        jsr Perform
        lda zp_rng_seed
        and #3
        tax
@aim:   jsr Alive
        bne @hit
        dex
        bpl @aim
        ldx #3
        bne @aim
@hit:   jsr Hurt
        jsr ShowDmg
        jsr Survivors
        jmp Round

; ---- battle helpers -----------------------------------------------------------------------------------------
Alive:                          ; Z = X has no hit points left
        lda zp_hp_lo,x
        ora zp_hp_hi,x
Return: rts

Hurt:                           ; X loses zp_dmg, halved by GUARD or the barrier
        lda zp_hero_flags,x
        lsr a
HurtFull:                       ; carry = halve
        lda zp_dmg
        sta zp_num
        lda zp_dmg+1
        bcc @full
        lsr a
        ror zp_num
@full:  sta zp_num+1
        sec
        lda zp_hp_lo,x
        sbc zp_num
        sta zp_hp_lo,x
        lda zp_hp_hi,x
        sbc zp_num+1
        sta zp_hp_hi,x
        bcs Return
        lda #0
        sta zp_hp_lo,x
        sta zp_hp_hi,x
        cpx #BOSS
        beq Return
        lda zp_obj_attr,x       ; the fallen change colour
        ora #2
        sta zp_obj_attr,x
        rts

MenuCmd:                        ; Y = command under the cursor
        lda zp_active_hero
        and #2
        asl a
        ora zp_cursor_pos
        tay
        rts

; Announce action Y, roll its number into zp_dmg, flash, shake, make a noise and wait.
Perform:
        sty zp_cmd
        ldx ActStr,y
        jsr Banner
        ldx zp_cmd
        lda zp_rng_seed         ; (base + 0..3) * 256 + 0..255
        sta zp_dmg
        and #3
        adc Power,x             ; carry is clear since SetRow's ROL, inside Banner
        cmp #>9999
        bcc @under
        lda #<9999
        sta zp_dmg
        lda #>9999
@under: sta zp_dmg+1
        lda Power,x
        sta zp_flash_timer
        sta zp_shake_timer
        eor #$07                ; white for 9999s, orange FLARE, blue CURAJA, violet LASH
        sta zp_flash_color
        jsr Sfx
        lda #36
Wait:                           ; A frames; returns with Z set
        sta zp_anim_timer
@loop:  jsr Frame
        dec zp_anim_timer
        bne @loop
        rts

ShowDmg:
        ldx #sDmg-Str
ShowNum:                        ; zp_dmg into string X, show it and hold it
        stx zp_str
        lda zp_dmg
        sta zp_num
        lda zp_dmg+1
        jsr ToDec
        ldx zp_str
        jsr Banner
        lda #44
        bne Wait

Sfx:                            ; noise: low X hisses, high X roars
        stx NOISE_LO
        lda #$04
        sta NOISE_VOL
        sta NOISE_HI
        rts

; ---- one frame: sprites, music, input, then vblank ------------------------------------------------------------
Frame:
        inc zp_frame_lo
        lda zp_rng_seed         ; r = 5r + odd
        asl a
        asl a
        adc zp_rng_seed
        adc #$35
        sta zp_rng_seed

        ldx #3                  ; the acting hero stands forward
@step:  lda HeroX,x
        cpx zp_active_hero
        bne @still
        sbc #14
@still: sta zp_obj_x,x
        dex
        bpl @step

        lda zp_frame_lo         ; ninjas pace, tendrils bob
        lsr a
        and #$08
        sta zp_obj_tile
        sta zp_obj_tile+1
        lda zp_frame_lo
        lsr a
        lsr a
        and #$0F
        cmp #$08
        bcc @bob
        eor #$0F
@bob:   tax
        ora #$38
        sta zp_obj_y+O_HEAD1
        sta zp_obj_y+O_CHAIN1
        txa
        eor #$77
        sta zp_obj_y+O_HEAD2
        sta zp_obj_y+O_CHAIN2
        lda zp_frame_lo         ; the shuriken glitters
        and #3
        ora #SYM
        sta zp_obj_attr+O_STAR1
        sta zp_obj_attr+O_STAR2

        ldx #OBJS-1             ; objects -> OAM
        ldy #0
@obj:   lda #0
@spr:   sta zp_part
        lsr a
        sta zp_row
        lda #0
        bcc @left
        lda #7                  ; + carry = 8
@left:  adc zp_obj_x,x
        sta OAM+3,y
        lda zp_row
        asl a
        asl a
        asl a
        adc zp_obj_y,x
        sta OAM,y
        lda zp_part             ; plain: tile pairs, right one first
        eor #1
        sta zp_digit
        lda zp_obj_attr,x
        and #SYM
        beq @attr
        lda zp_row              ; mirrored: one tile per row, right one flipped
        sta zp_digit
        lda zp_part
        lsr a
        lda #0
        ror a
        lsr a
@attr:  ora zp_obj_attr,x
        sta OAM+2,y
        lda zp_digit
        clc
        adc zp_obj_tile,x
        sta OAM+1,y
        iny
        iny
        iny
        iny
        lda zp_part
        adc #1
        cmp zp_obj_parts,x
        bne @spr
        dex
        bpl @obj

        lda zp_frame_lo         ; music: a sixteenth every 8 frames
        and #7
        bne @pads
        inc zp_music_pos
        lda zp_music_pos
        lsr a
        lsr a
        and #$0C
        tay
        ldx zp_music_bar        ; the fanfare is one bar, over and over
        beq @bar
        txa
@bar:   sta zp_num
        lda zp_music_pos
        and #3
        ora zp_num
        tax
        lda Arp,x
        sta SQ1_LO
        lda #$08
        sta SQ1_HI
        lda zp_music_pos
        lsr a
        bcs @pads
        tya
        lsr a
        lsr a
        tay
        lda Bass,y
        sta TRI_LO
        lda #$09
        sta TRI_HI

@pads:  ldy zp_joy_curr
        ldx #1
        stx JOY1
        stx zp_joy_curr
        dex
        stx JOY1
@bit:   lda JOY1
        lsr a
        rol zp_joy_curr
        bcc @bit
        tya
        eor #$FF
        and zp_joy_curr
        sta zp_joy_pressed

        lda zp_frame_lo         ; one hero's numbers per frame, "9999 99"
        and #3
        sta zp_part
        tay
        lda zp_hero_res,y
        sta zp_num
        lda #0
        ldx #sStat-Str+3
        jsr ToDec
        ldy zp_part
        lda zp_hp_lo,y
        sta zp_num
        lda zp_hp_hi,y
        ldx #sStat-Str
        jsr ToDec
        lda #TILE_BLANK
        sta sStat+4

@vbl:   bit PPUSTATUS
        bpl @vbl
        lda #>OAM
        sta OAMDMA
        lda #$3F                ; flash: the backdrop alternates
        sta PPUADDR
        ldx #0
        stx PPUADDR
        ldy #$0F
        lda zp_flash_timer
        beq @back
        dec zp_flash_timer
        and #8
        beq @back
        ldy zp_flash_color
@back:  sty PPUDATA
        ldy zp_part
        lda #20
        jsr SetRow
        ldx #sStat-Str
        ldy #8                  ; 7 characters and a blank
        bne PrintStr

; ---- numbers and text -----------------------------------------------------------------------------------------------
Banner:                         ; string X in the top window
        txa
        pha
        jsr Frame
        lda #$20
        sta PPUADDR
        lda #$46
        sta PPUADDR
        pla
        tax
        ldy #21
PrintStr:                       ; string X (shorter than Y), blanks up to Y tiles, scroll
        lda Str,x
        bmi @pad
        sta PPUDATA
        inx
        dey
        bne PrintStr
@pad:   lda #TILE_BLANK
@blank: sta PPUDATA
        dey
        bne @blank

        sty PPUSCROLL
        lda zp_shake_timer
        beq @still
        dec zp_shake_timer
        and #3
@still: sta PPUSCROLL
        lda #$10                ; NMI off, background from pattern table 1
        sta PPUCTRL
        rts

ToDec:                          ; A:zp_num -> four digits at Str+X
        sta zp_num+1
        ldy #3
@digit: lda #0
        sta zp_digit
@sub:   lda zp_num
        cmp Pow10Lo,y
        lda zp_num+1
        sbc Pow10Hi,y
        bcc @store
        sta zp_num+1
        lda zp_num
        sbc Pow10Lo,y
        sta zp_num
        inc zp_digit
        bne @sub
@store: lda zp_digit
        sta Str,x
        inx
        dey
        bpl @digit
        rts

SetRow:                         ; column A of status row Y (screen row 20 + 2Y)
        clc
        adc RowLo,y
        tax
        lda #$11
        cpy #2
        rol a                   ; $22 or $23
        sta PPUADDR
        stx PPUADDR
        rts

; ---- data -------------------------------------------------------------------------------------------------------------
HeroX:  .byte 176,194,180,198
;             FIGHT THROW GUARD  --  CURAJA ARISE FLARE BAHAMUT BEAM LASH DOUBLE BARRIER CHARGE
Cost:   .byte    0,    1,    0,  255,    8,   14,   12,   18
Power:  .byte  $19,  $27,    0,    0,  $15,  $27,  $20,    $27,  $0E, $14, $1C,   $08,    $08
ActStr: .byte sFight-Str,sThrow-Str,sGuard-Str,sNone-Str
        .byte sCuraja-Str,sArise-Str,sFlare-Str,sBahamut-Str
        .byte sBeam-Str,sLash-Str,sDouble-Str,sVoid-Str,sCharge-Str

Pow10Lo:.byte <1,<10,<100,<1000
Pow10Hi:.byte >1,>10,>100,>1000
RowLo:  .byte $80,$C0,$00,$40

E_ = $80                        ; ends a string
Str:
sStat:  .byte "9999 99"
sNone:  .byte E_
sFight: .byte "FIGHT",E_
sThrow: .byte "THROW",E_
sGuard: .byte "GUARD",E_
sCuraja:.byte "CURAJA",E_
sArise: .byte "ARISE",E_
sFlare: .byte "FLARE",E_
sBahamut:.byte "BAHAMUT",E_
sCloud: .byte "CLOUD OF DARKNESS",E_
sDouble:.byte "DOUBLE "
sBeam:  .byte "PARTICLE BEAM",E_
sLash:  .byte "DARK LASH",E_
sVoid:  .byte "VOID BARRIER",E_
sCharge:.byte "CHARGING",E_
sDmg:   .byte "0000 DMG",E_
sHeal:  .byte "0000 HP",E_
sVictory:.byte "VICTORY!",E_
sOver:  .byte "GAME OVER"

; Low byte of the 2A03 period; the high byte is fixed (0 for the lead, 1 for the bass).
Arp:    .byte $FD,$D5,$A9,$7E, $D5,$A9,$8E,$D5, $BE,$A9,$8E,$BE, $E1,$A9,$96,$70
        .byte $D5,$A9,$8E,$6A
Bass:   .byte $FC,$3F,$AA,$53
