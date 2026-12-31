# Mailbox protocol between the U8001 and the U880: console, clock and disks

The U880 program is mutoscpa of MUTOS-plus and is not changed.  "Source" is a line of
`mutos8k-plus/mutos-plus/mutos_io/src/mutoscpa.mac` (read, not changed).  "measured" means seen on the
emulated machine with the kernel of this tree (`tests/test_kernel_start.py`); "doc" means read from the source
or a document only; for the disks see the last section.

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

## Disks

Driver `z8001/md.c`, boot program `z8001stand/load.c`.  Root mount, file system and raw transfers of user processes,
swapping and errors under a mounted file system are measured by `tests/test_md_root.py`.  "measured" in this section: `tests/test_md_guest.py` (the
driver) and `tests/test_boot.py` (the boot program), both on GIDE drives of the emulated machine.  Floppy units have
not been used by BSD 8000: everything about them is "doc".

### Message

| byte | name | meaning for class 0 (disk) |
|---|---|---|
| 0 | cmd | 0 |
| 1 | unit | 0-3 floppy, 4-7 GIDE drive |
| 2 | dir | 0 read, 1 write, 2 format (not used); bit 7: no vector (the boot program polls byte 3) |
| 3 | stat | cleared by the sender; 1 done, 0xC0 error |
| 4-5 | seg | physical segment of 64 KB, 0..63 |
| 6-7 | addr | offset in it, even |
| 8-9 | cnt | bytes, at most 4096 and a multiple of 128; written back: bytes transferred, 0 on error |
| 10-11 | blkh | ignored by the U880 (the kernel writes 0) |
| 12-13 | blk | first sector of 512 bytes of the drive |

| statement | source | proof |
|---|---|---|
| the block number is read from bytes 12-13 of the message only | 1221-1255 (PLATTE: IX+18/19), 2956-2958 (the DCB holds the message at +6) | measured (counter-check "block in the upper word") |
| count above 0x10FF halts the U880 with "L"; the number of records of 128 bytes is 2 * high byte + bit 7 of the low byte, so a rest below 128 is dropped | 1229-1240 | doc; the driver sends at most 4096, rounded up to 128 |
| count 0 transfers nothing | 1389 ff. (PL_LOOP) | doc (never sent) |
| status 1 and the count in whole records on success, 0xC0 and count 0 on error | 1419-1434 (PL_GUT, PL_FEHLER) | measured (errors: sector behind the drive, unit without a drive) |
| a transfer must not cross a boundary of 64 KB: the U880 maps two neighbouring pages of one segment, so it would go on at the start of that segment | 1016-1036 (SEITE_ABBILDEN) | measured: split transfers are right, and a driver without the split fails the same check; that the U880 wraps inside the segment is read from the source |
| a segment of 64 or above halts the U880 with "S" | 1061 ff. (EM_BUS) | doc |
| all 8 units share one descriptor (DCB0): a second disk message while one is under way halts the U880 with "B", whatever the unit | 783-797, 2870-2885 (TAB_KL0) | doc; the driver has one queue and one message under way (measured: four requests at once) |
| vector 0x0A, delivered below level 5 of the latch; the status byte of the identifier is not set for disks | 2958-2959 (DCB0: 0AH, 05H), 130-180 (MELDEN) | measured (vector); level: doc |
| with a vector, data of a read are copied to the memory when the vector is delivered, not before | 130-160 (MELDEN) | doc |

The driver runs at splbio() (level 5) while it changes its queue.  `iodone()` follows the last message of a request.
A failed message is sent again up to 10 times, then the request ends with EIO and `harderr()`.

### Drives

| unit | drive | sectors | source |
|---|---|---|---|
| 0-3 | floppy; the operator assigns the drives at the start | 608 or 1440 | doc: m8kboot.mac 507-569 |
| 4-7 | GIDE drive = one head of the card, CP/A drive named in the patch block of M8KBOOT | 16000 | 814-865 (PL_HD: SPT 128, OFF 0, HD_BLOCKS); measured |

A request on units 4-7 that begins at or behind sector 16000, or reaches behind it, is refused (measured).

The sector `s` of unit `u` lies in the GIDE image at LBA `((s / 32) * 16 + u - 3) * 63 + s % 32`, for a system disk
whose drive C: is head 0 (the one of the emulator project; `tools/gide211.py`).  Measured: the boot and driver tests
write and read the image at these places.

M8KBOOT leaves the table of units at physical EB80 (`M8KC`, version, 8, root unit and flags, 8 times type, CP/A
drive, sectors; m8kboot.mac 25-29, 507-575).  The boot program takes the root unit from it (0 or above 7: unit 2)
and copies it to 0x300 of the data of the kernel (`MB_M8KC`), where `md.c` reads it once.

### The root drive and its sector 1

Before it lets the U8001 go, the U880 reads sector 1 of the root unit and checks that it looks like the super block
of a V7 file system (497-600, WURZEL_PRUEFEN): s_isize (bytes 0-1) at least 2, s_fsize (bytes 2-5) above it, below
65536 and at most the first sector of the swap area of MUTOS (13952 on a hard disk, 250 on a floppy), s_nfree
(bytes 6-7) at most 50.  Otherwise it asks the operator and tries again (measured: without the mark the U8001 does
not start).  The super block of 2.11BSD is at byte 1024, so sector 1 of a 2.11BSD disk is free but for a label.
Therefore the root drive carries a **mark** there: s_isize 2, s_fsize 3, s_nfree 0, the rest zero
(`tools/gide211.py`).  Consequences:

* there are no disk labels on any drive; the partitions are fixed (below);
* the driver refuses to write sector 1 of any drive (EROFS), so `newfs` or `dd` cannot destroy the mark;
* a program that makes a root drive must write the mark (`tools/gide211.py put` does).

### Partitions

`minor = unit * 8 + partition`, major 5 (block), 14 (character).

| partition | GIDE drive (sectors) | floppy |
|---|---|---|
| a | 0 .. 11903, file system (root on unit 4) | the whole disk |
| b | 11904 .. 15999, swap (2 MB) | - |
| c | 0 .. 15999, the whole drive | the whole disk |

A request that begins at the end of a partition is an end of file, one behind it EINVAL, one that reaches over the
end is shortened and `b_resid` says by how much.  `partition_check()` of `ufs_disksubr.c` is not used: it shortens
`b_bcount` with `dbtob()`, which counts in blocks of 1024 bytes, not in sectors.  `DIOCGPART` and `DIOCGDINFO`
return this table; nothing can be written.

Raw transfers (`/dev/rmd*`) must be whole sectors from an even address, else EINVAL: the U880 counts in records of
128 bytes and would change memory behind a shorter buffer.
