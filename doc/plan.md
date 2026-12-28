# Plan: 2.11BSD PL500 on the Z8001 with the EM1024 MMU

As of 2026-12-28.  Facts are marked *measured* or *assumed*; everything else is
intent.  "MUTOS-plus" is the V7 system of the MUTOS 8000 project (mutos8k).

## 1. Goal and limits

A multi-user 2.11BSD for the robotron A5120.16, as close to the original as the
hardware allows.

* Required hardware: EM1024 board with its mapper, GIDE hard disk.  There is no
  version for the EM256 and none for diskettes.
* Left out at first: networking, quotas.  INGRES is not part of the import.
* MUTOS-plus continues independently, with its own plan.

## 2. Rules

* `211bsd` holds original sources only.  Z8001 code goes next to the PDP-11 code
  (`usr/src/sys/z8001`); shared files change as little as possible.
* Parts taken from mutos8k are copied, naming the commit they come from.
* The emulator and the DiskTool stay in the separate project a5120emu.
* Every change comes with a test.  Documentation separates measured facts from
  assumptions.

## 3. What is there

| Need | Starting point |
|---|---|
| C front end | `c0` of PL500: names up to 32 characters, `unsigned char/long`, `void` |
| Code generator, optimizer | `c1`, `c2` of mutos8k, from the same V7 compiler line |
| Assembler, linker | `as`, `ld` of mutos8k; `ld` already links program overlays |
| Machine-dependent kernel | MUTOS-plus: traps, context switch, mapper, swap, floating point emulation |
| Disk, terminal, printer | mailbox drivers of MUTOS-plus and its U880 side |

The interface from `c0` to `c1` was compared at patch level 431 (*measured*):
of 167 constants common to both `c1.h`, 163 are equal.  The other four follow
from the wider type field (4 instead of 3 bits).  Some operator numbers have
different meanings, for example 107 (`PTOI1` there, `ZRSH` in mutos8k).

## 4. Milestones

### M0: compiler probe on the host

* Join `c0` of PL500 with `c1` of mutos8k: type field, new types, unsigned
  operators, clashing operator numbers.
* Run small generated programs on the Z8000 core on the host.
* Compile `sys/sys`; measure text and data per module.

**Gate.**  Go on only if the generated programs compute correctly and the kernel
data, with buffers and tables, fits into a 64 KB data space.  Otherwise this
plan changes.

### M1: tool chain

* Names of up to 32 characters in `c1`, `c2`, `as`, `ld`, `nm`, `ar` and in the
  object format.
* Everything builds on the host.
* Proof: test set on the Z8000 core, and the tests in `usr/src/lib/ccom/TEST`.

### M2: design of the machine-dependent part

* Memory map, kernel overlays through the mapper, u area, traps, system call
  interface, signal frame.
* The result is a document, no code.

### M3: the kernel starts

* Console, clock, disk through the existing U880 side, root file system mounted.
* The host needs a way to make a 2.11BSD root file system by then.
* Proof in the emulator: the kernel prints its start messages, mounts the root
  and gets as far as starting `/etc/init`.

### M4: shell

* libc: Z8001 versions of the PDP-11 assembler sources (59 `.s` files).
* `init`, `sh`, basic commands; `fork`, `vfork`, `exec`, swapping, signals.
* The DiskTool learns the 2.11BSD file system (in a5120emu).

### M5: multi-user system

* `getty`, `login`, `csh` with job control, `vi`, `fsck`, `cron`.
* Load tests and a regression set modelled on `kregress` of MUTOS-plus.

### M6: self-hosting

* Compiler and kernel build themselves in the guest, up to a fixed point.

### M7: later

* Networking (SLIP), and real hardware once the board is built.

## 5. Risks

* **Kernel text.**  60 files of `sys/sys` at patch level 431 gave 92.8 KB of text
  with another Z8000 compiler, without optimizer, drivers and machine-dependent
  part (*measured*).  The kernel needs overlays.
* **Kernel data.**  Not measured; decided by the gate after M0.
* **No instruction restart.**  The Z8001 cannot repeat an aborted instruction.
  The stack can only grow through the warning zone of the mapper.
* **Disk space.**  Four drives of 8 MB hardly hold the system and all sources
  (*assumed*).
* **Speed** at 4 to 8 MHz is not measured.
* **Hardware.**  The EM1024 exists only in the emulator and in simulation so far.

## 6. Status

| Milestone | Status |
|---|---|
| Import of PL500 | done 2026-12-28, [import_pl500.md](import_pl500.md) |
| M0 | next |
| M1 to M7 | open |
