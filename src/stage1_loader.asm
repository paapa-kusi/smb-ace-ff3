; stage1_loader.asm - controller-port bootloader, runs in zero page that SMB1 leaves alone.
;
; Stage 0 types these bytes into RAM, one controller-chosen instruction per frame, and then
; jumps here from inside SMB1's NMI handler (so NMI is off, and stays off).
;
; It copies two bytes per frame, controller 1 then controller 2, to $0300 and up until it
; reaches page `load_end`, then jumps to $0300. The first overlay raises load_end and jumps
; back here to fetch the second one.
;
; A new frame is found by the sprite-0 flag, not the vblank flag: reading $2002 in the very
; cycle vblank starts loses that vblank, and over 900 frames that would drop data. The
; sprite-0 flag has no such race. Both overlays keep a sprite 0 that hits.

.include "ff3_ram.inc"

bits = $C7                      ; shift register for one controller

Loader:
        ldy #0
        sty load_ptr
        lda #>PAYLOAD
        sta load_ptr+1
        sty PPUSCROLL           ; back to the left edge of nametable 0, where the status bar
        lda #$10                ; is: SMB1 normally scrolls away below sprite 0, and it would
        sta PPUCTRL             ; no longer hit. BIT $2002 below resets the write toggle.
Pair:   bit PPUSTATUS           ; wait for the flag to clear (pre-render line) ...
        bvs Pair
@hit:   bit PPUSTATUS           ; ... and to be set again: exactly once per frame
        bvc @hit
        ldx #1                  ; latch both controllers
        stx JOY1
        dex
        stx JOY1
Pad:    lda #1                  ; marker bit: falls out into carry after 8 shifts
        sta bits
@bit:   lda JOY1,x
        lsr a
        rol bits
        bcc @bit
        lda bits
        sta (load_ptr),y
        iny
        bne @next
        inc load_ptr+1
@next:  inx
        cpx #2
        bcc Pad
        lda load_ptr+1
        cmp load_end
        bne Pair
        jmp PAYLOAD
LoaderEnd:
