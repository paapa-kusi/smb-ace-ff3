; ff3_screen.asm - first overlay at $0300: paints the battle screen, then loads the battle.
;
; Drawing the screen and filling the tables happens once, so it does not have to share the
; 1,280 bytes at $0300-$07FF with the battle engine. This overlay runs, sends the stage 1
; loader back to work, and is overwritten by ff3_boss.bin.

.include "ff3_ram.inc"
.include "smb1_chr_map.inc"

ENGINE_END_PAGE = $08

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

        lda #$3F
        sta PPUADDR
        stx PPUADDR
        ldy #0
        jsr Unpack
        lda #$20
        sta PPUADDR
        stx PPUADDR
        jsr Unpack
        lda #7
        sta zp_part
@rows:  ldy #WinRow-Screen
        jsr Unpack
        dec zp_part
        bne @rows
        jsr Unpack

        ldx #0                  ; hero names, screen rows 20, 22, 24, 26
@name:  txa
        and #3
        bne @chr
        txa
        lsr a
        lsr a
        tay
        lsr a
        ora #$22
        sta PPUADDR
        lda NameLo,y
        sta PPUADDR
@chr:   lda Names,x
        sta PPUDATA
        inx
        cpx #16
        bne @name

        ldx #InitEnd-Init-1
@init:  lda Init,x
        sta zp_obj_x,x
        dex
        bpl @init
        lda #3
        sta zp_boss_count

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
        inx
        stx PPUSCROLL
        stx PPUSCROLL
        lda #$10
        sta PPUCTRL
        lda #$1E
        sta PPUMASK
        jmp LOADER

Unpack:                         ; Screen+Y -> PPU: $80 = end, $81-$DF,tile = run, else literal
        lda Screen,y
        iny
        cmp #$80
        beq @end
        ldx #1
        bcc @run
        cmp #$E0
        bcs @run
        and #$7F
        tax
        lda Screen,y
        iny
@run:   sta PPUDATA
        dex
        bne @run
        beq Unpack
@end:   rts                     ; X = 0

NameLo: .byte $8E,$CE,$0E,$4E
Names:  .byte "NIN1NIN2SAG1SAG2"

; Copied to zp_obj_x: the object tables, then hit points and resources.
; objects:      nin1 nin2 sag1 sag2 head head chain chain -- lady --  star star cursor
Init:
        .byte   176, 194, 180, 198, 120, 120, 104, 104,  56, 56, 56,   0,  0, 16
        .byte    40,  72, 104, 128,   0,   0,   0,   0,  76, 84, 92, OFF,OFF,OFF
        .byte TILE_NINJA,TILE_NINJA,TILE_SAGE,TILE_SAGE,TILE_SERPENT,TILE_SERPENT,TILE_FIRE,TILE_FIRE
        .byte TILE_LADY_1,TILE_LADY_2,TILE_LADY_3,TILE_STAR_1,TILE_STAR_2,TILE_FIRE
        .byte FLIP,FLIP,1|SYM,1|SYM,2,2,3,3,2|FLIP,2|FLIP,2|SYM,SYM,SYM,3
        .byte 8,8,6,6,4,4,2,2,2,2,2,2,2,1
        .byte <9999,<9999,<9999,<9999,$FF
        .byte >9999,>9999,>9999,>9999,$FF
        .byte 8,8,99,99
InitEnd:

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
        ; rows 27-29, then the attribute table
        .byte TILE_BLANK,$9E,TILE_FRAME_H,$C1,TILE_BLANK
        .byte $88,$00,$84,$55,$84,$00,$55,$82,$AA,$55,$84,$00,$55,$5A,$5A,$55
        .byte $84,$00,$84,$05,$9C,$00,$80
