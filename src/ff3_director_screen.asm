; ff3_director_screen.asm - first overlay at $0300 of the Director's Cut.
;
; Paints the battle screen, fills OAM and leaves the core's tables in spare RAM. It runs once,
; sends the stage 1 loader back to work, and is overwritten by ff3_director_core.bin.

.include "ff3_director_ram.inc"
.include "smb1_chr_map.inc"
.include "ff3_director_tables.inc"

ENGINE_END_PAGE = $08
zp_part = $00
zp_row  = $01
FLIP    = $40
SYM     = $04                   ; mirror the right column
OBJS    = 12

Start:
        ldx #$FF
        txs
        inx
        stx PPUCTRL             ; NMI off: its vector is in ROM and points at SMB1
        stx PPUMASK
        stx SND_CHN             ; silence SMB1
@zero:  lda #0
        cpx #LOADER             ; keep the loader and its variables
        bcs @oam
        sta $00,x
@oam:   lda #OFF
        sta OAM,x
        inx
        bne @zero

        ldx #TABLES1_LEN-1
@tab1:  lda Tab1,x
        sta TABLES1,x
        dex
        bpl @tab1
        ldx #TABLES2_LEN-1
@tab2:  lda Tab2,x
        sta TABLES2,x
        dex
        bpl @tab2
        ldx #0
@side:  lda Side,x
        sta STABLES,x
        inx
        cpx #SideStop-Side
        bne @side
        ldx #StateEnd-State-1
@state: lda State,x
        sta ZCODE,x
        dex
        bpl @state

        ldx #0                  ; objects -> OAM: tile pairs, or one mirrored tile per row
        ldy #4*S_CURSOR
@obj:   lda #0
@spr:   sta zp_part
        lsr a
        sta zp_row
        lda #0
        bcc @left
        lda #7                  ; + carry = 8
@left:  adc ObjX,x
        sta OAM+3,y
        lda zp_row
        asl a
        asl a
        asl a
        adc ObjY,x
        sta OAM,y
        lda zp_part
        eor #1
        sta zp_tmp
        lda ObjAttr,x
        and #SYM
        beq @attr
        lda zp_row
        sta zp_tmp
        lda zp_part
        lsr a
        lda #0
        ror a
        lsr a
@attr:  ora ObjAttr,x
        and #$FF-SYM
        sta OAM+2,y
        lda zp_tmp
        clc
        adc ObjTile,x
        sta OAM+1,y
        iny
        iny
        iny
        iny
        lda zp_part
        adc #1
        cmp ObjParts,x
        bne @spr
        inx
        cpx #OBJS
        bne @obj

        lda #$3F
        sta PPUADDR
        lda #0
        sta PPUADDR
        ldx #<Screen
        ldy #>Screen
        jsr Unpack
        lda #$20
        sta PPUADDR
        ldy #0
        sty PPUADDR
        jsr Next
        lda #7
        sta zp_row
@rows:  ldx #<WinRow
        ldy #>WinRow
        jsr Unpack
        dec zp_row
        bne @rows
        jsr Next

        lda #$14                ; the sliver of the next nametable that a shake uncovers
        sta PPUCTRL
        lda #$24
        sta PPUADDR
        ldx #0
        stx PPUADDR
        ldy #30
@edge:  sta PPUDATA             ; $24 is also the blank tile
        dey
        bne @edge
        stx PPUCTRL

@name:  txa                     ; hero names, screen rows 20, 22, 24, 26
        and #3
        bne @chr
        txa
        lsr a
        lsr a
        tay
        lda RowHi,y
        sta PPUADDR
        lda RowLo,y
        sec
        sbc #6
        sta PPUADDR
@chr:   lda Names,x
        sta PPUDATA
        inx
        cpx #16
        bne @name

        lda #$0F
        sta SND_CHN
        lda #ENGINE_END_PAGE    ; 8: also a pulse sweep that is off
        sta SQ1_SWEEP
        sta load_end
        lda #$82
        sta SQ1_VOL
        lda #$20
        sta TRI_CTRL

        lda #7                  ; sprite 0 on the top window's frame, for the loader
        sta OAM
        lda #$20                ; tile $20, behind the background, at x = $20
        sta OAM+1
        sta OAM+2
        sta OAM+3
        lda #>OAM               ; rendering is off, so this need not wait for vblank
        sta OAMDMA
        ldx #0
        stx zp_tmp
        stx zp_part
        stx zp_row
        stx zp_num
        stx zp_num+1
        lda #5
        sta zp_items
        stx PPUSCROLL
        stx PPUSCROLL
        lda #$10
        sta PPUCTRL
@vbl:   bit PPUSTATUS           ; show it from the top of a frame
        bpl @vbl
        lda #$1E
        sta PPUMASK
        jmp LOADER

; YX -> PPU until $80; $81-$DF,tile = run, else literal. Next goes on after the last end.
Unpack: stx zp_num
        sty zp_num+1
Next:   ldy #0
@byte:  jsr Fetch
        cmp #$80
        beq Done
        ldx #1
        bcc @run
        cmp #$E0
        bcs @run
        and #$7F
        tax
        jsr Fetch
@run:   sta PPUDATA
        dex
        bne @run
        beq @byte
Fetch:  lda (zp_num),y
        inc zp_num
        bne Done
        inc zp_num+1
Done:   rts

Names:  .byte "NIN1NIN2SAG1SAG2"

; cursor, nin1 nin2 sag1 sag2, head1 chain1, head2 chain2, her three parts
ObjX:   .byte  16, 176,194,180,198, 120,104, 120,104, 56,56,56
ObjY:   .byte OFF,  40, 72,104,128,  56, 56, 119,119, 76,84,92
ObjTile:.byte TILE_FIRE-1, TILE_NINJA,TILE_NINJA,TILE_SAGE,TILE_SAGE
        .byte TILE_SERPENT,TILE_FIRE,TILE_SERPENT,TILE_FIRE, TILE_LADY_1,TILE_LADY_2,TILE_LADY_3
ObjAttr:.byte 3, FLIP,FLIP,1|SYM,1|SYM, 2,2,2,2, 2|FLIP,2|FLIP,2|SYM
ObjParts:.byte 1, 8,8,6,6, 4,2,4,2, 2,2,2

State:  .incbin "ff3_director_zcode.bin"
        .byte 0,0,0,0, 0,$FF,0,0                        ; the handshake, an empty ring
        .byte $98,0,$78,0,$98,0                         ; BobV
        .byte <9999,<9999,<9999,<9999,<60000,0
        .byte >9999,>9999,>9999,>9999,>60000,0
        .byte 8,8,99,99
StateEnd:
.assert StateEnd-State = STATE_END-ZCODE, error, "state"

Tab1:   .byte $FD,$D5,$A9,$7E, $D5,$A9,$8E,$D5, $BE,$A9,$8E,$BE, $E1,$A9,$96,$70
        .byte $FC,$3F,$AA,$53
;             FIGHT THROW GUARD -- CURAJA ARISE FLARE BAHAMUT BEAM DOUBLE LASH DRAIN
        .byte    23,   39,    0, 0,    23,    0,   33,     39,  13,    28,  19,   16
        .byte     5,    0,    0, 0,     2,    0,    0,      0,   2,     4,   2,    0
Tab1End:
.assert Tab1End-Tab1 = TABLES1_LEN, error, "tables 1"
.assert TABLES1+TABLES1_LEN <= LOADER, error, "tables 1 reach the loader"

Tab2:   .byte 0,1,0,255, 8,14,12,18
        .byte 4*S_NIN1,4*S_NIN2,4*S_SAG1,4*S_SAG2,4*S_HEAD1
        .byte $22,$22,$23,$23,$20,$20
        .byte $94,$D4,$14,$54,$57,$42
        .byte <1,<10,<100,<1000,<10000
        .byte >1,>10,>100,>1000,>10000
        .byte <55000,<45000, >55000,>45000
        .byte 1,4
        .byte ACT_BEAM  |ACT_LASH*16                    ; phase 1
        .byte AN_BARRIER|ACT_DRAIN*16, ACT_BEAM  |ACT_LASH*16, ACT_BEAM|ACT_DRAIN*16
        .byte AN_CHARGE |ACT_LASH*16,  ACT_DOUBLE|ACT_LASH*16
        .byte 0, 2,3,1, 5,4
Tab2End:
.assert Tab2End-Tab2 = TABLES2_LEN, error, "tables 2"

Side:   .incbin "ff3_director_side.bin"
SideStop:

Screen:                         ; palettes
        .byte $0F,$30,$02,$21, $0F,$04,$1A,$24, $0F,$04,$06,$16, $84,$0F
        .byte $0F,$02,$16,$30, $0F,$11,$27,$30, $0F,$13,$2A,$30, $0F,$16,$27,$30
        .byte $80
        ; rows 0-19: top window, Cloud of Darkness, top edge of the lower windows
        .byte $A1,TILE_BLANK,$9E,TILE_FRAME_H,TILE_BLANK,TILE_BLANK
        .byte TILE_FRAME_V,$9C,TILE_BLANK,TILE_FRAME_V,TILE_BLANK,TILE_BLANK
        .byte $9E,TILE_FRAME_H,$A8,TILE_BLANK
        .byte $81,TILE_DOME_L,$81,TILE_DOME_R,$9B,TILE_BLANK
        .byte TILE_CLOUD_TL,TILE_CLOUD_TR,$84,TILE_BODY,TILE_CLOUD_TL,TILE_CLOUD_TR,$97,TILE_BLANK
        .byte TILE_CLOUD_L,$88,TILE_BODY,TILE_CLOUD_R,$95,TILE_BLANK
        .byte TILE_CLOUD_L,$83,TILE_BODY,TILE_VOID_3,TILE_VOID_1
        .byte TILE_VOID_2,TILE_VOID_3,$83,TILE_BODY,TILE_CLOUD_R,$94,TILE_BLANK
        .byte TILE_CLOUD_BL,TILE_CLOUD_B1,TILE_BODY,TILE_VOID_1,$84,TILE_BLANK
        .byte TILE_VOID_2,TILE_BODY,TILE_CLOUD_B2,TILE_CLOUD_BR,$96,TILE_BLANK
        .byte TILE_CLOUD_L,TILE_VOID_2,$84,TILE_BLANK,TILE_VOID_1,TILE_CLOUD_R,$98,TILE_BLANK
        .byte TILE_CLOUD_L,TILE_VOID_1,$84,TILE_BLANK,TILE_VOID_3,TILE_CLOUD_R,$97,TILE_BLANK
        .byte TILE_CLOUD_TL,TILE_BODY,TILE_VOID_2,$84,TILE_BLANK
        .byte TILE_VOID_1,TILE_BODY,TILE_CLOUD_TR,$95,TILE_BLANK
        .byte TILE_CLOUD_L,$83,TILE_BODY,TILE_VOID_1,TILE_VOID_3
        .byte TILE_VOID_2,TILE_VOID_1,$83,TILE_BODY,TILE_CLOUD_R,$94,TILE_BLANK
        .byte $8C,TILE_BODY,$94,TILE_BLANK
        .byte TILE_CLOUD_BL,TILE_CLOUD_B1,TILE_CLOUD_B2,$86,TILE_BODY
        .byte TILE_CLOUD_B1,TILE_CLOUD_B2,TILE_CLOUD_BR,$97,TILE_BLANK
        .byte TILE_CLOUD_BL,TILE_CLOUD_B1,TILE_CLOUD_B2,TILE_CLOUD_B1,TILE_CLOUD_B2,TILE_CLOUD_BR
        .byte $D6,TILE_BLANK,$9E,TILE_FRAME_H,TILE_BLANK,$80
WinRow:                         ; rows 20-26: sides of the two lower windows
        .byte TILE_BLANK,TILE_FRAME_V,$89,TILE_BLANK,TILE_FRAME_V,TILE_FRAME_V
        .byte $91,TILE_BLANK,TILE_FRAME_V,TILE_BLANK,$80
        ; rows 27-29, then the attributes: right of her, everything uses palette 3
        .byte TILE_BLANK,$9E,TILE_FRAME_H,$C1,TILE_BLANK
        .byte $88,$00
        .byte $83,$55,$81,$DD,$84,$FF, $55,$82,$AA,$81,$DD,$FF,$FF,$FF,$FF
        .byte $55,$5A,$5A,$81,$DD,$84,$FF, $83,$05,$0D,$84,$0F
        .byte $98,$00,$80
