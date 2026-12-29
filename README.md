# BSD 8000

Work in progress: a port of 2.11BSD to the Zilog Z8001 / U8001.  The target is
the robotron A5120.16 with the EM1024 board, which has a custom paged MMU
(4 KB pages, separate instruction and data spaces, up to 4 MB of memory).

**Status:** nothing runs yet.  The tree holds the unmodified sources of 2.11BSD
patch level 500 (PDP-11).  Milestone M0, a compiler probe on the host, is in
progress; its state is in the plan.

## Goal

A multi-user 2.11BSD, as close to the original as the hardware allows, first in
the emulator and later on the real machine.  It needs the EM1024 board and a
GIDE hard disk.  Networking comes last.

The way there, with milestones and risks: [doc/plan.md](doc/plan.md).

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
| `doc`, `tools`, `tests` | documentation, host tools and tests of this project |
| `mk` | entry point: `./mk test`, `./mk regress` |

How the sources were imported, and what was left out:
[doc/import_pl500.md](doc/import_pl500.md).

## Building and testing

Needs Linux with Python 3, pytest, a C++ compiler, and the emulator project
beside this one (or its path in `K1520EMU`).  The compiler passes run as Z8001
programs on the host under `tools/m8krun`; the first ones come from the
MUTOS 8000 disk of the emulator project.

## Rules

* PDP-11 code stays in place; Z8001 code goes next to it (`usr/src/sys/z8001`
  beside `usr/src/sys/pdp`).  Shared files are changed as little as possible,
  so that later patch levels still merge.
* Every change comes with a test; a regression test runs before every merge
  ([doc/plan.md](doc/plan.md), section 7).

## Related projects

* MUTOS 8000 / MUTOS-plus (mutos8k): UNIX V7 for the same machine; source of the
  compiler back end, assembler, linker and board support
* a5120emu: emulator of the A5120.16 with the EM1024, debugger and DiskTool

## Licence

New code of this project: BSD 3-Clause, see [LICENSE](LICENSE).  The imported
2.11BSD sources keep their own terms: they are copyright of the Regents of the
University of California and others, and code that goes back to UNIX V7 falls
under the Caldera licence of 2002.
