; ff3_director_tables.inc - the core's helpers in RAM outside its own 1,280 bytes.
; ff3_director_screen.asm holds the contents and asserts that they match these addresses.

TABLES1  = STATE_END            ; $4E-$79
Arp      = TABLES1              ; [16] low byte of the 2A03 period, lead
Bass     = Arp+16               ; [4]
Base     = Bass+4               ; [12] per action: base damage / 256
Span     = Base+12              ; [12] random bits added to it
TABLES1_LEN = 44

TABLES2  = ZTABLES              ; $CA-$FE
Cost     = TABLES2              ; [8]
First    = Cost+8               ; [5] first OAM byte of each hero, and one past the last
RowHi    = First+5              ; [6] where each status line goes
RowLo    = RowHi+6              ; [6]
Pow10Lo  = RowLo+6              ; [5]
Pow10Hi  = Pow10Lo+5            ; [5]
BarLo    = Pow10Hi+5            ; [2] her hit points in phases 1 and 2
BarHi    = BarLo+2              ; [2]
Script   = BarHi+2              ; [2] where their scripts start
Acts     = Script+2             ; [6] per round of the script: first act, second act * 16
NextAct1 = Acts+6               ; [6] the round after it
TABLES2_LEN = 53
