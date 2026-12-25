; ff3_director_core.asm - resident engine of the Director's Cut, at $0300-$07FF.
;
; Rules, input, numbers and the state of the battle live here. Pictures and text do not:
; whenever something should happen on screen, the core writes a stream number to zp_req and
; plays back whatever arrives on controller port 2. `Frame` reads 16 bits from $4017 every
; frame (a Four Score's controllers 2 and 4), stores them in a 96-byte ring, and runs the
; finished packets in vblank. See tools/compile_streams.py for the other end.
;
; NMI stays off, because its vector is in ROM and points at SMB1.

.include "ff3_director_ram.inc"
.include "smb1_chr_map.inc"
.include "ff3_director_tables.inc"

Start:
        ldx #ZTABLES-VEL-1      ; the loader's place becomes the velocity table
        lda #0
@vel:   sta VEL,x
        dex
        bpl @vel

; ---- choose commands -------------------------------------------------------------------------
Round:
        lda #0
        sta zp_hero
        lda #AN_ROUND
        jsr BeginPhase
Select:
        ldx zp_hero
        cpx #4
        bcs Resolve
        lda #CMD_GUARD          ; what the fallen do if someone raises them this round
        sta zp_queued,x
        lda zp_flags,x
        bmi NextHero
        lda #0
        sta zp_flags,x
        lda #AN_MENU
        jsr Begin               ; the menu draws itself while the cursor already works
        lda #0
@move:  and #3
        sta zp_cursor
        asl a
        asl a
        asl a
        asl a
        adc #159
        sta OAM+4*S_CURSOR
@wait:  jsr Frame
        lda zp_joy_pressed
        asl a
        bcs @pick               ; A
        bmi @again              ; B
        and #$18                ; up, down
        beq @wait
        and #$08
        lsr a
        lsr a                   ; 0 or 2
        adc zp_cursor
        sbc #0                  ; carry is clear: minus 1
        jmp @move
@again: jsr StepBack            ; start over with the first hero
        jmp Round
@pick:  lda zp_hero
        and #2
        asl a
        ora zp_cursor
        tay
        ldx zp_hero
        lda zp_res,x
        cmp Cost,y
        bcs @can
        ldy #CMD_GUARD          ; cannot pay (or an empty line): take cover, never get stuck
@can:   sty zp_queued,x
        cpy #CMD_GUARD
        bne @done
        inc zp_flags,x
@done:  jsr StepBack
NextHero:
        inc zp_hero
        bne Select

; ---- the party acts ------------------------------------------------------------------------------
Resolve:
        lda #OFF
        sta OAM+4*S_CURSOR
        ldx #0
Act:
        stx zp_hero
        lda zp_flags,x
        bmi NextAct
        ldy zp_queued,x
        cpy #CMD_GUARD
        beq NextAct
        sty zp_cmd
        lda zp_res,x
        sec
        sbc Cost,y
        sta zp_res,x
        lda #AN_OUT
        jsr Begin
        jsr Perform
        jsr StepBack
NextAct:
        ldx zp_hero
        inx
        cpx #4
        bcc Act

; ---- Cloud of Darkness acts twice --------------------------------------------------------------------
Boss:
        ldx zp_script
        lda Acts,x
        and #$0F
        jsr Foe
        ldx zp_script
        lda NextAct1,x
        sta zp_script
        lda Acts,x
        lsr a
        lsr a
        lsr a
        lsr a
        jsr Foe
        jmp Round

Foe:                            ; act A
        tay
        cpy #AN_BARRIER
        bcs @show
        cpy #ACT_LASH
        bcs @one
        ldx zp_phase            ; the beams hit everybody
        jsr PlayRoll
        ldx #3
@all:   jsr Hurt
        dex
        bpl @all
        bmi @fell
@show:  bne @charge
        lda #1
        sta zp_barrier
@charge:ldx #0
        tya
        jmp Play
@one:   lda zp_rng
        and #3
        tax
        cpy #ACT_DRAIN
        bne @aim
        ora #2                  ; VOID DRAIN prefers a sage
        tax
@aim:   lda zp_flags,x
        bpl @hit
        dex
        bpl @aim
        ldx #3
        bne @aim
@hit:   stx zp_target
        jsr PlayRoll
        ldx zp_target
        jsr Hurt
        lda zp_num              ; one target: show what it really lost
        sta zp_dmg_lo
        lda zp_num+1
        sta zp_dmg_hi
        lda zp_cmd
        cmp #ACT_DRAIN
        bne @fell
        cpx #2
        bcc @fell               ; a ninja has no MP to lose
        lda zp_res,x
        sbc #10
        bcs @mp
        lda #0
@mp:    sta zp_res,x
@fell:  jsr ShowNum

Fallen:                         ; those who just fell kneel; returns while somebody stands
        ldx #3
@hero:  stx zp_target
        lda zp_hp_lo,x
        ora zp_hp_hi,x
        bne @next
        lda zp_flags,x
        bmi @next
        lda #$80
        sta zp_flags,x
        lda #AN_KO
        jsr Play
@next:  ldx zp_target
        dex
        bpl @hero
        jsr Down
        cmp #$8F
        bne Return
        lda #AN_GAMEOVER+1
Forever:                        ; stream A over and over
        sta zp_cmd
@again: lda zp_cmd
        jsr Request             ; waits for the last one
        jmp @again

Victory:
        jsr StepBack
        ldx #0
        lda #AN_DEATH
        jsr Play
        jsr Down
        bmi Forever             ; always
Down:                           ; $80 + a mask of the fallen: the cheer's number
        ldx #3
        lda #AN_CHEER/16        ; $80 + the fallen, who do not jump
@mask:  ldy zp_flags,x
        cpy #$80
        rol a
        dex
        bpl @mask
Return: rts

; ---- one command -------------------------------------------------------------------------------------
Perform:                        ; hero zp_hero does zp_cmd
        ldx zp_hero
        ldy zp_cmd
        cpy #CMD_CURAJA
        bcc @ninja
        beq Curaja
        cpy #CMD_ARISE
        beq Arise
        ldx zp_phase            ; FLARE, BAHAMUT
        jsr PlayRoll
        lsr zp_barrier
        bcc Blow
        ldx #0
        lda #AN_BREAK
        jsr Begin               ; runs on under the number
        bne Blow                ; always
@ninja: jsr PlayRoll
        lda zp_cmd
        bne Blow                ; THROW goes past the barrier
        lda zp_barrier
        beq Blow
        lsr zp_dmg_hi
        ror zp_dmg_lo
Blow:
        ldx #BOSS
        jsr HurtFull
        jsr ShowNum
        lda zp_hp_lo+BOSS
        ora zp_hp_hi+BOSS
        bne Return
        sta zp_barrier
        inc zp_phase
        ldx zp_phase
        cpx #3
        beq Victory
        lda BarLo-1,x
        sta zp_hp_lo+BOSS
        lda BarHi-1,x
        sta zp_hp_hi+BOSS
        lda Script-1,x
        sta zp_script
        lda #AN_PHASE
        jmp Play

Arise:
        ldx #3
@who:   lda zp_flags,x
        bmi Raise
        dex
        bpl @who
        rts                     ; nobody is down
Raise:  stx zp_target
        jsr PlayRoll
        ldx zp_target
        lda #0
        sta zp_flags,x
Full:   lda #<9999
        sta zp_hp_lo,x
        lda #>9999
        sta zp_hp_hi,x
        rts

Curaja:                         ; the numbers climb by 256 a frame
        jsr PlayRoll
        ldx #0
        stx zp_dmg_lo
        lda zp_dmg_hi
        sta zp_target
@tick:  ldx #3
@hero:  lda zp_flags,x
        bmi @next
        inc zp_hp_hi,x
        lda zp_hp_hi,x
        cmp #>9999
        bcc @next
        jsr Full
@next:  dex
        bpl @hero
        lda #1
        jsr ShowFor
        dec zp_target
        bne @tick

ShowNum:                        ; show zp_dmg in the message window for a while
        lda #40
ShowFor:
        sta zp_timer
        inc zp_items            ; one more status line
@loop:  jsr Frame
        dec zp_timer
        bne @loop
        dec zp_items
        rts

; ---- numbers -------------------------------------------------------------------------------------------------
Hurt:                           ; hero X loses zp_dmg, or 45% of it behind GUARD
        lda zp_flags,x
        lsr a
        bcc HurtFull
        jsr Guarded
        jmp Lose
HurtFull:
        lda zp_dmg_lo
        sta zp_num
        lda zp_dmg_hi
        sta zp_num+1
Lose:   sec
        lda zp_hp_lo,x
        sbc zp_num
        sta zp_hp_lo,x
        lda zp_hp_hi,x
        sbc zp_num+1
        sta zp_hp_hi,x
        bcs @ok
        lda #0
        sta zp_hp_lo,x
        sta zp_hp_hi,x
@ok:    rts

ToDec:                          ; zp_num -> Y+1 digits at zp_buf+X, blanks for leading zeros
        lda #TILE_BLANK
        sta zp_lead
@digit: lda #0
        sta zp_tmp
@sub:   lda zp_num
        cmp Pow10Lo,y
        lda zp_num+1
        sbc Pow10Hi,y
        bcc @store
        sta zp_num+1
        lda zp_num
        sbc Pow10Lo,y
        sta zp_num
        inc zp_tmp
        lda #0
        sta zp_lead
        beq @sub
@store: lda zp_tmp
        ora zp_lead
        sta zp_buf,x
        inx
        dey
        bne @digit
        lda zp_num              ; the last one is what is left, and never blank
        sta zp_buf,x
        rts

; ---- requests ------------------------------------------------------------------------------------------------
Play:                           ; stream A for X; returns at its cue, or at its end with Z set
        jsr Begin
@wait:  jsr Frame
        lda zp_cue
        bne @cue
        lda zp_req
        bne @wait
@cue:   rts
StepBack:
        lda #AN_BACK
        ldx zp_hero
        bpl Begin               ; always
BeginPhase:
        ldx zp_phase
Begin:                          ; ask for stream A for X as soon as the last one is over
        sta zp_tmp
        txa
        asl a
        asl a
        asl a
        asl a
        asl a
        ora zp_tmp
        adc #1                  ; carry is clear
Request:
        pha
@busy:  lda zp_req
        beq @free
        jsr Frame
        jmp @busy
@free:  sta zp_cue
        pla
        sta zp_req
        rts

; ---- one frame ------------------------------------------------------------------------------------------------
Frame:
        inc zp_frame
        lda zp_rng              ; 255 values from 0 on, then the same again
        asl a
        bcs @rng
        eor #$1D
@rng:   sta zp_rng
        jsr Music

        ldx #1                  ; tendrils: still while a stream is on its way ...
        lda zp_on
        bne @move               ; ... and the stream's from then on
        lda zp_req
        bne @bob
        inc zp_bob
        lda zp_bob
        lsr a
        lsr a
        lsr a
        and #3
        tax
@bob:   ldy #5
@head:  lda BobV,x
        sta VEL+S_HEAD1,y
        lda BobV+2,x
        sta VEL+S_HEAD2,y
        dey
        bpl @head

@move:  ldx #SPRITES-1          ; every sprite moves by its velocity
@spr:   lda VEL,x
        beq @next
        txa
        asl a
        asl a
        tay
        lda VEL,x
        and #$0F
        clc
        adc OAM+3,y
        sec
        sbc #8
        sta OAM+3,y
        lda VEL,x
        lsr a
        lsr a
        lsr a
        lsr a
        clc
        adc OAM,y
        sec
        sbc #8
        sta OAM,y
@next:  dex
        bpl @spr

        ldy zp_joy_curr
        ldx #1
        stx JOY1
        stx zp_joy_curr
        stx zp_in+1
        dex
        stx JOY1
        stx zp_in
@one:   lda JOY1
        lsr a
        rol zp_joy_curr
        bcc @one
@two:   lda JOY2
        lsr a
        rol zp_in+1
        rol zp_in
        bcc @two
        tya
        eor #$FF
        and zp_joy_curr
        sta zp_joy_pressed

        lda zp_on               ; ---- stream receiver
        bne @store
        lda zp_req
        beq @hud
        cmp zp_in+1             ; the answer: (preroll, our own number)
        bne @hud
        lda zp_in
        sta zp_wait
        inc zp_on
        bne @hud
@store: ldx zp_head
        lda zp_in
        sta RING,x
        lda zp_in+1
        sta RING+1,x
        inx
        inx
        cpx #RING_LEN
        bcc @keep
        ldx #0
@keep:  stx zp_head

@hud:   ldy zp_hud              ; ---- one status line per frame
        iny
        cpy zp_items
        bcc @line
        ldy #0
@line:  sty zp_hud
        cpy #BOSS
        bcs @num
        ldx First,y             ; colours: own, amber when hurt, dark when down
        lda zp_flags,y
        asl a
        lda #2
        bcs @paint
        lda zp_hp_hi,y
        cmp #10
        lda #3
        bcc @paint
        tya
        lsr a
@paint: sta zp_tmp
@attr:  lda OAM+2,x
        and #$FC
        ora zp_tmp
        sta OAM+2,x
        inx
        inx
        inx
        inx
        txa
        cmp First+1,y
        bcc @attr
        lda zp_res,y
        sta zp_num
        lda #0
        sta zp_num+1
        ldx #5                  ; three digits: the first one is always the gap
        ldy #2
        jsr ToDec
@num:   ldy zp_hud
        lda zp_hp_lo,y
        sta zp_num
        lda zp_hp_hi,y
        sta zp_num+1
        ldx #0
        ldy #4
        jsr ToDec

        ldy #8                  ; "9999 99", or just a number
        ldx zp_hud
        cpx #BOSS
        bcc @vbl
        ldy #5
@vbl:   bit PPUSTATUS
        bpl @vbl
        lda #>OAM
        sta OAMDMA
        lda RowHi,x
        sta PPUADDR
        lda RowLo,x
        sta PPUADDR
        ldx #0
@out:   lda zp_buf,x
        sta PPUDATA
        inx
        dey
        bne @out
        lda zp_on
        beq SetScroll
        lda zp_wait
        beq Packet
        dec zp_wait

SetScroll:                      ; shake: every other pair of frames
        lda zp_frame
        and #2
        tax
        beq @on
        lda zp_shake_x
        ldx zp_shake_y
@on:    sta PPUSCROLL
        stx PPUSCROLL
        lda #$10                ; NMI off, background from pattern table 1
        sta PPUCTRL
        rts

; ---- stream packets, run in vblank ----------------------------------------------------------------------------------
OpSound:                        ; 05 register value
        jsr Get
        and #$0F
        tay
        jsr Get
        sta APU,y
Packet: jsr Get
        beq SetScroll           ; 00: end of this frame
        bmi @wait
        tay
        dey
        beq OpTiles
        dey
        beq OpSprites
        dey
        beq OpPalette
        dey
        bne @five
        jmp OpShake
@five:  dey
        beq OpSound
        dey
        bne @cue
        jmp OpVelocity
@cue:   inc zp_cue              ; 07: the blow lands
        bne Packet
@wait:  cmp #$FF
        beq @end
        and #$7F                ; 80+n: end of this frame, and n idle ones
        sta zp_wait
        bpl SetScroll
@end:   ldx #0                  ; FF: over
        stx zp_req
        stx zp_on
        stx zp_head
        dex
        stx zp_tail
        bmi SetScroll

OpPalette:                      ; 03 number c0 c1 c2 c3
        lda #$3F
        sta PPUADDR
        jsr Get
        asl a
        asl a
        ldy #4
        sty zp_run
        sty zp_len
        bne Low
OpTiles:                        ; 01 hi lo len tile...   hi bit 6: downwards, len bit 7: run
        jsr Get
        sta PPUADDR
        asl a
        bpl @right
        lda #$14
        sta PPUCTRL
@right: jsr GetPair
Low:    sta PPUADDR
@next:  jsr Get
@same:  sta PPUDATA
        dec zp_len
        beq @end
        bit zp_run
        bmi @same
        bpl @next
@end:   lda #$10
        sta PPUCTRL
        bne Packet              ; always

OpSprites:                      ; 02 first count (y tile attr x)...   count bit 7: copies
        jsr GetPair
        asl a
        asl a
        tay
        asl zp_len
        asl zp_len
@next:  jsr Get
@put:   sta OAM,y
        iny
        dec zp_len
        beq Again
        bit zp_run
        bpl @next
        lda zp_len
        and #3
        bne @next
@copy:  lda OAM-4,y
        sta OAM,y
        iny
        dec zp_len
        bne @copy
Again:  jmp Packet

OpShake:                        ; 04 x y noise
        jsr Get
        sta zp_shake_x
        jsr Get
        sta zp_shake_y
        jsr Get
        beq Again
        sta NOISE_LO            ; pitch; its fade is register C
        sta NOISE_HI
        bne Again               ; always

OpVelocity:                     ; 06 first count v...   count bit 7: one for all
        jsr GetPair
        tay
@next:  jsr Get
@same:  sta zp_tmp
        tya
        and #SPRITES-1
        tax
        lda zp_tmp
        sta VEL,x
        iny
        dec zp_len
        beq Again
        bit zp_run
        bmi @same
        bpl @next

GetPair:                        ; a byte for A, and a length
        jsr Get
        pha
        jsr Get
        sta zp_run
        and #$7F
        sta zp_len
        pla
        rts
CoreEnd:

; ---- between the ring and the stack, and in zero page: ----------------------------------------------------------------
; ff3_director_screen.asm carries these routines and puts them there.
        .org STABLES
Music:                          ; a sixteenth every 8, 7, 6 frames
        dec zp_music_tick
        bpl @done
        lda zp_phase
        cmp #3
        beq @done               ; she is beaten: from here on the streams make the music
        eor #7                  ; 7 - phase
        sta zp_music_tick
        inc zp_music_pos
        lda zp_music_pos
        lsr a
        lsr a
        and #$0C
        tay
        sta zp_tmp
        lda zp_music_pos
        and #3
        ora zp_tmp
        tax
        lda Arp,x
        sta SQ1_LO
        lda #$08
        sta SQ1_HI
        lda zp_music_pos
        lsr a
        bcs @done
        tya
        lsr a
        lsr a
        tay
        lda Bass,y
        sta TRI_LO
        lda #$09
        sta TRI_HI
@done:  rts

PlayRoll:                       ; play stream Y for X, then roll its number into zp_dmg
        sty zp_cmd
        tya
        jsr Play
        ldy zp_cmd
        lda zp_rng
        lsr a
        adc #95
        sta zp_dmg_lo
        lda zp_rng
        and Span,y
        clc
        adc Base,y
        cmp #>9999
        bcc @ok
        lda #<9999
        sta zp_dmg_lo
        lda #>9999
@ok:    sta zp_dmg_hi
        rts

Guarded:                        ; zp_num = 45% of the damage, keeps X
        lda #116
        sta zp_tmp
        lda #0
        sta zp_num
        sta zp_num+1
        ldy #8
@bit:   lsr zp_tmp
        bcc @no
        clc
        lda zp_num
        adc zp_dmg_lo
        sta zp_num
        lda zp_num+1
        adc zp_dmg_hi
        sta zp_num+1
@no:    ror zp_num+1
        ror zp_num
        dey
        bne @bit
        rts

SideEnd:
        .org ZCODE
Get:                            ; next byte from the ring; flags follow it
        ldx zp_tail
        inx
        cpx #RING_LEN
        bcc @ok
        ldx #0
@ok:    stx zp_tail
        lda RING,x
        rts
ZEnd:
.assert ZEnd <= zp_req, error, "Get is too long"
.assert SideEnd <= STACK_FLOOR, error, "the side block reaches the stack"
