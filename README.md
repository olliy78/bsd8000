# BSD 8000

Work in progress: a port of 2.11BSD to the Zilog Z8001 / U8001.  The target is
the robotron A5120.16 with the EM1024 board, which has a custom paged MMU
(4 KB pages, separate instruction and data spaces, up to 4 MB of memory).

**Status:** nothing runs yet.  The tree holds the unmodified sources of 2.11BSD
patch level 500 (PDP-11); no code has been ported so far.

## Branches

| Branch | Contents |
|---|---|
| `211bsd` | original 2.11BSD sources only, one commit per patch level (tag `pl500`) |
| `main` | the port; new patch levels are merged from `211bsd` |

## Layout

| Path | Contents |
|---|---|
| `usr/src` | sources of 2.11BSD, kernel in `usr/src/sys` |
| `usr/include` | installed headers (mostly links into the kernel tree) |
| `sys` | link to `usr/src/sys`, as `/sys` on a running system |
| `VERSION` | version file of 2.11BSD |
| `doc`, `tools` | documentation and host tools of this project |

How the sources were imported, and what was left out:
[doc/import_pl500.md](doc/import_pl500.md).

## Rules

* PDP-11 code stays in place; Z8001 code goes next to it (`usr/src/sys/z8001`
  beside `usr/src/sys/pdp`).  Shared files are changed as little as possible,
  so that later patch levels still merge.
* The compiler back end, assembler, linker and the board support are to come
  from the MUTOS 8000 project of the same author.

## Licence

2.11BSD is copyright of the Regents of the University of California and, for
the code that goes back to UNIX V7, falls under the Caldera licence of 2002.
Many files carry notices of their own, which apply to them.  A licence for the
new code of this project has not been chosen yet.
