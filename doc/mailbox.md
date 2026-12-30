# Mailbox protocol between the U8001 and the U880: console and clock

The U880 program is mutoscpa of MUTOS-plus and is not changed.  "Source" is a line of
`mutos8k-plus/mutos-plus/mutos_io/src/mutoscpa.mac` (read, not changed).  "measured" means seen on the
emulated machine with the kernel of this tree (`tests/test_kernel_start.py`); "doc" means read from the source
or a document only.  The disk is not part of this document (M3.5).

## Message

The U8001 puts a message of 14 bytes into its memory, writes its physical address to the word at physical 0006
and sets bit 4 of the latch A33 (port 0x80; INT-16 is a pulse: set and clear).  The kernel keeps messages and
buffers in the fixed area of its data space, where data address = physical address (`machine/mbx.h`).

| byte | name | meaning |
|---|---|---|
| 0 | cmd | 2 * class: 0 disk, 2 printer, 4 console and tty, 6 floppy |
| 1 | unit | 0 = console |
| 2 | dir | 0 read, 1 write; bit 7: no vector when done |
| 3 | stat | written by the U880 when done (console output: 1) |
| 4-5 | seg | physical segment of the data |
| 6-7 | addr | offset of the data |
| 8-9 | cnt | byte count |
| 10-13 | blk, spare | disk only |

| statement | source | proof |
|---|---|---|
| the pointer is read from offset 0006 and cleared by the U880; 14 bytes are copied | 731-757 (ISR_ANFRAGE) | measured (console output) |
| the U880 gets the bus only when the U8001 answers /TRQ8: MO must be active (instruction MSET), otherwise EM_BUS waits for ever with the interrupts of the U880 off | 1061-1070 (EM_BUS); emulator doc 17_a5120_16.md section 7.4 | measured (without MSET no character appeared) |
| a second message for a device that is still busy stops the U880 with "B" | 783-797 | doc |
| data of a write are copied from the memory when the message is taken | 814-820 | measured |
| the unit that is done writes the status into byte 3; with dir bit 7 no vector follows and the level of the U8001 does not matter | 130-160, 176-177 (MELDEN) | measured (polled output at level 7) |
| with a vector, the U880 waits until /VI is free and the level of the latch is below the level of the device (console: 4) | 137-144, 2973-2975 (DCB3: vector 0x24, level 4) | doc (the kernel does not use it) |
| console output: cnt characters through CONOUT of the BIOS; cnt 0 would mean 65536 | 266-285 (KONSOLE_AUS) | measured; cnt 0 doc |

Each console message of the kernel has at most 64 characters (CNBUFSZ) and dir bit 7.

## Vectors to the U8001

The U880 writes the status byte to port 0xAC and the vector to 0xAD.  The U8001 reads the identifier with the
status byte as its high byte and the vector as its low byte.

| vector | meaning | status byte | condition | source | proof |
|---|---|---|---|---|---|
| 0x02 | clock | ticks of 20 ms since the last one (8 bits) | level below 6, /VI free | 681-711 (ISR_TAKT) | measured: 50 Hz |
| 0x22 | key | the character | level below 4, /VI free; one key per vector | 195-208, 1141-1154 | measured (echo) |
| 0x24 | console output done | - | level below 4 | 2973-2975 | doc |

* The clock is CTC 0x0D channel 1 of the U880, programmed by INIT of mutoscpa (620 ff.).  A level of 6 or 7 of
  the U8001 delays the vector; the ticks add up in one byte, so up to 255 ticks (5.1 s) are not lost.
* Keys come from the keyboard buffer of the BIOS, polled once per tick (681-699): no key is read while level 4
  or above is held, they wait in a queue of the U880.
* The vectors are accepted only with VIE on, that is at level 0 of the kernel.
