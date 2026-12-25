; smb1_chr_map.inc - SMB1 CHR-ROM tile numbers used by the battle engine.
; Every constant is checked against a real ROM by tools/verify_chr_tiles.py: each TILE_ line's
; `crc` is the CRC-32 of that 16-byte tile, so a wrong number or a wrong ROM fails the check.
; `bg` tiles live in pattern table 1 ($1000), `spr` tiles in pattern table 0 ($0000).

TILE_BLANK    = $24    ; bg crc=ECBB4B55 empty tile
TILE_BANG     = $2B    ; bg crc=E5043D19 exclamation mark
TILE_FRAME_H  = $DD    ; bg crc=BB99FF8A two-tone bar: window top/bottom
TILE_FRAME_V  = $4A    ; bg crc=5D45D578 solid with light right edge: window side
TILE_CLOUD_L  = $35    ; bg crc=C993AD4A cloud, left puff
TILE_CLOUD_TL = $36    ; bg crc=E202D0DE cloud, top left
TILE_CLOUD_TR = $37    ; bg crc=61F08AF5 cloud, top right
TILE_CLOUD_R  = $38    ; bg crc=C16B2615 cloud, right puff
TILE_CLOUD_BL = $39    ; bg crc=60B26289 cloud, bottom left
TILE_CLOUD_B1 = $3A    ; bg crc=F3DFFAEF cloud, bottom with shading
TILE_CLOUD_B2 = $3B    ; bg crc=B00714B2 cloud, bottom with shading
TILE_CLOUD_BR = $3C    ; bg crc=961EE776 cloud, bottom right
TILE_BODY     = $25    ; bg crc=7BD5C66F solid colour 1: body of the cloud
TILE_DOME_L   = $B8    ; bg crc=F77924B8 dome, left half
TILE_DOME_R   = $B9    ; bg crc=0B4AE619 dome, right half
TILE_VOID_1   = $EC    ; bg crc=7278D2FB noise: rim of the void
TILE_VOID_2   = $ED    ; bg crc=E218DDF4 noise: rim of the void
TILE_VOID_3   = $F3    ; bg crc=DA9D22FE noise: rim of the void

TILE_NINJA    = $00    ; spr crc=DFEEB32B big Mario, walking frames: $00-$07 and $08-$0F
TILE_SAGE     = $CD    ; spr crc=78CE38C8 mushroom retainer: $CD-$CF, mirrored
TILE_SERPENT  = $BE    ; spr crc=B1FE1C55 Bowser's head: $BE-$C1
TILE_LADY_1   = $7A    ; spr crc=EDD6631E princess, head: $7A-$7B
TILE_LADY_2   = $DA    ; spr crc=21A1212B princess, torso: $DA-$DB
TILE_LADY_3   = $D8    ; spr crc=DF4EF7E7 princess, gown: $D8, mirrored
TILE_STAR_1   = $8D    ; spr crc=7E6189BF Starman, top half, mirrored
TILE_STAR_2   = $E4    ; spr crc=EF902A5A Starman, bottom half, mirrored
TILE_FIRE     = $64    ; spr crc=D3041B7D fireball: $64-$65

; The Director's Cut also uses these, through tools/choreography.py.
TILE_BEAM_2   = $26    ; bg crc=A8DD4B20 solid colour: beams and pillars of light
TILE_BEAM_3   = $27    ; bg crc=3FB3C61A solid colour: beams and pillars of light
TILE_DASH     = $28    ; bg crc=61D2698B hyphen
TILE_NINJA_1  = $01    ; spr crc=6078D7A4 big Mario, standing
TILE_NINJA_2  = $02    ; spr crc=A36AC5FA big Mario, standing
TILE_NINJA_3  = $03    ; spr crc=44FB381E big Mario, standing
TILE_NINJA_4  = $04    ; spr crc=C16BA734 big Mario, standing
TILE_NINJA_5  = $05    ; spr crc=3BAA4797 big Mario, standing
TILE_NINJA_6  = $06    ; spr crc=E2D7AA45 big Mario, standing
TILE_NINJA_7  = $07    ; spr crc=755B7F0B big Mario, standing
TILE_KNEEL_1  = $08    ; spr crc=7BC48CB2 big Mario, crouching: head
TILE_KNEEL_2  = $09    ; spr crc=745D2148 big Mario, crouching: head
TILE_KNEEL_3  = $58    ; spr crc=F88951A2 big Mario, crouching: body
TILE_KNEEL_4  = $59    ; spr crc=8D8B1BA6 big Mario, crouching: body
TILE_KNEEL_5  = $5A    ; spr crc=E121655C big Mario, crouching: body
TILE_CHEER_0  = $20    ; spr crc=6D9B6851 big Mario, jumping: a fist in the air
TILE_CHEER_1  = $21    ; spr crc=7BF0D3AC big Mario, jumping: a fist in the air
TILE_CHEER_2  = $22    ; spr crc=AE158EA6 big Mario, jumping: a fist in the air
TILE_CHEER_3  = $23    ; spr crc=C0BE0522 big Mario, jumping: a fist in the air
TILE_CHEER_4  = $24    ; spr crc=1D1F1133 big Mario, jumping: a fist in the air
TILE_CHEER_5  = $25    ; spr crc=9157B1D8 big Mario, jumping: a fist in the air
TILE_CHEER_6  = $26    ; spr crc=30653A20 big Mario, jumping: a fist in the air
TILE_CHEER_7  = $27    ; spr crc=BE760C02 big Mario, jumping: a fist in the air
TILE_SAGE_2   = $CE    ; spr crc=E666F53C mushroom retainer
TILE_SAGE_3   = $CF    ; spr crc=A8DE3935 mushroom retainer
TILE_LADY_1B  = $7B    ; spr crc=6EE6B9FA princess, head
TILE_LADY_2B  = $DB    ; spr crc=CBC429A1 princess, torso
TILE_DRAGON_1 = $BF    ; spr crc=ED6B2994 Bowser: head
TILE_DRAGON_2 = $C0    ; spr crc=069EA974 Bowser: head
TILE_DRAGON_3 = $C1    ; spr crc=2D744D7D Bowser: head
TILE_DRAGON_4 = $C2    ; spr crc=88FFA78E Bowser: head
TILE_DRAGON_5 = $C3    ; spr crc=85FB47A0 Bowser: body
TILE_DRAGON_6 = $C4    ; spr crc=91D902DD Bowser: body
TILE_DRAGON_7 = $C5    ; spr crc=F1E80A84 Bowser: body
TILE_DRAGON_8 = $C6    ; spr crc=D19019CE Bowser: body
TILE_DRAGON_9 = $C7    ; spr crc=DD562305 Bowser: body
TILE_DRAGON_10= $C8    ; spr crc=57F0743D Bowser: body
TILE_MOUTH_2  = $C9    ; spr crc=BECF91BA Bowser: open mouth
TILE_MOUTH_1  = $CA    ; spr crc=34715CC6 Bowser: open mouth
TILE_WING     = $7E    ; spr crc=C64A3DDC triangle: Bahamut's wing
TILE_BURST    = $66    ; spr crc=4CE94CFC firework: a quarter of it
TILE_COIN     = $61    ; spr crc=374C437B spinning coin: healing
TILE_RING     = $74    ; spr crc=0A1A88C6 small ring
TILE_ORB      = $75    ; spr crc=812F7171 orb: the barrier
TILE_SLASH    = $EE    ; spr crc=6718BAE2 shard: a blade's trail
TILE_FIRE_2   = $65    ; spr crc=BAA1E2CC fireball, other half
TILE_NOTHING  = $FC    ; spr crc=ECBB4B55 empty tile

; Text: digits are tiles $00-$09 and letters $0A-$23.
.charmap ' ', $24
.charmap '!', $2B
.charmap '0', $00
.charmap '1', $01
.charmap '2', $02
.charmap '3', $03
.charmap '4', $04
.charmap '5', $05
.charmap '6', $06
.charmap '7', $07
.charmap '8', $08
.charmap '9', $09
.charmap 'A', $0A
.charmap 'B', $0B
.charmap 'C', $0C
.charmap 'D', $0D
.charmap 'E', $0E
.charmap 'F', $0F
.charmap 'G', $10
.charmap 'H', $11
.charmap 'I', $12
.charmap 'J', $13
.charmap 'K', $14
.charmap 'L', $15
.charmap 'M', $16
.charmap 'N', $17
.charmap 'O', $18
.charmap 'P', $19
.charmap 'Q', $1A
.charmap 'R', $1B
.charmap 'S', $1C
.charmap 'T', $1D
.charmap 'U', $1E
.charmap 'V', $1F
.charmap 'W', $20
.charmap 'X', $21
.charmap 'Y', $22
.charmap 'Z', $23
