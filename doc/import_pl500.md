# Import of 2.11BSD patch level 500

Source: <https://www.tuhs.org/Archive/Distributions/UCB/2BSD/2.11BSD-PL500/>,
file `PL500.tap.bz2` (installation tape, SIMH TAP format, November 2026).

    md5     d8bfa71cd021f46fe3a759087cca893d   (as listed in md5sums)
    sha256  198e8ca3d1e76ee17ea28b63040488ce9bec3c9157233ffc6272eae7fd19eaf9

Repeat the import with

    python3 tools/import_tape.py PL500.tap.bz2 DESTDIR

which gives exactly the tree of the tag `pl500`.

## What was imported

| Tape file | Contents | Here |
|---|---|---|
| 0-4 | boot block and standalone programs | not imported (PDP-11 binaries) |
| 5 | dump of the root file system | only `VERSION` |
| 6 | `/usr` without `/usr/src` | only `usr/include` |
| 7 | `/usr/src/sys` | `usr/src/sys` |
| 8 | the rest of `/usr/src` | `usr/src` |

Not imported from file 6 are, among others, the binaries, `/usr/doc` and INGRES
(`/usr/ingres`).

## Left out of files 7 and 8

| Path | Reason |
|---|---|
| `usr/src/new/rcs` | notice: "No part of this software may be sold or distributed ... without the prior written permission of the author" |
| `usr/src/local/ddd` | notice: only "for uncommercial purposes" |
| `usr/src/sys/pdp/enable34.[ch]`, `mch_iopage.h` | ABLE Computer: "may not be disclosed ... to sites not licensed by the University of California" |
| `usr/src/games/pdp/zork` | PDP-11 binaries and game data without source; rights unclear |
| `usr/src/new/m11/m11.x` | PDP-11 binary |

The notices were found with a text search for typical phrases, not by reading
every file; this is not a legal review.  Makefiles and PDP-11 files that refer
to the missing files are unchanged.

Git does not keep owners, times, empty directories and most permission bits; the
tape remains the reference for those.
