# Building and starting the kernel (M3.2, M3.3, M3.5)

The kernel of BSD 8000 configures, compiles, links and starts on the emulated A5120.16 with the EM1024 and its mapper: boot program,
start code, `main()`, `startup()`, the mount of the root file system and `/etc/init`.  What M5.3 writes (crash dumps) is a stub that
calls `panic()` with its name.  The disk driver and the boot program that reads `/unix` from the disk are M3.5; memory, mapping and
process switch: `memory.md`.

## How to build

```
./mk kernel [-o DIR] [-j N] [--no-cache]        # -> DIR/unix, default work/kernel
```

`tools/kbuild.py` copies the sources it needs to `DIR/src` (the layout of `/usr/src`), runs `conf/config BSD8000` there, reads the object
lists, options and link command from the Makefiles that `config` wrote, compiles with stage 2 of the tool chain under `m8krun`, links
with `ld -X -i -k` and runs `checksys`.  It also assembles the boot program `DIR/boot`.  `config` is never run in the source tree: it writes `sys/h/localopts.h`, the link `sys/machine`
and the directory of the machine.

In the guest the same kernel is built with `make` in the configured directory (*measured*: `tests/test_kernel.py`, byte for byte equal;
the whole test file takes 4 to 5 minutes).  `vers.c` holds a fixed text with `IDENT`, no date, user, host or path.

## Configuration

`conf/BSD8000` is a description like `GENERIC` with the line `Z8001 YES` (`LINEHZ` 50, `MAXUSERS` 6, `NBUF` 32; no network, quota or
UNIBUS devices).  With that line `config` links `sys/machine` to `z8001`, writes `Make.sys` without the spl script, copies `Make.z8001`
and appends `Make.z8unix` to the Makefile.  Without it the output is that of PL500 (`tests/test_config.py`).

| file | what |
|---|---|
| `conf/Make.z8unix` | base, three overlays, link, `checksys`; the form of `Make.sunix` |
| `conf/Make.z8001` | the machine dependent objects and the routines taken from `lib/libc`; the form of `Make.pdp` |
| `sys/z8001/` | headers, `conf.c`, `clock.c`, `cons.c`, `trap.c`, `kern_pdp.c`, `mch_*.[cs]`, `scb.s`, `genassym.c`, `stubs.c` |
| `sys/z8001/memmap.h` | the fixed addresses, for C and assembler (`tests/test_kernel_constants.py` compares with `design/memory.json`) |

`scb.o` is linked first: its data are the fixed area 0000 to 03FF of the data space.  `param.o` is last.

## Sizes (*measured*, this state)

| | text in the modules | in `unix`, rounded to 4,096 | limit | free below the limit |
|---|---|---|---|---|
| base | 32,826 + 170 thunks of 12 bytes = 34,866 | 36,864 | 40,960 | 6,094 |
| overlay 1 (segment 5) | 21,074 | 24,576 | 24,576 | 3,502 |
| overlay 2 (segment 6) | 17,482 | 20,480 | 24,576 | 7,094 |
| overlay 3 (segment 7) | 21,762 | 24,576 | 24,576 | 2,814 |
| data + BSS (from 0000) | 4,788 + 17,728 = 22,516 | | 45,056 | 22,540 |

`checksys` refuses a base over 40 KB, an overlay over 24 KB, a fourth overlay and data and BSS above B000; `tests/test_kernel.py`
asks for 2 KB of reserve on top.  With M3.4 and M3.5 the base had grown to 38,030 bytes, which is ten pages; `sys_inode` moved
to overlay 2 (M3.5).  The disk driver `md.o` is about 2,000 bytes of text in the base.  The boot program has 3,570 bytes in its
file (M8KBOOT: at most 60,288).  The floating point emulation of MUTOS-plus is not taken over: a floating point instruction
gives SIGILL.

## Which module is where

`tools/kcalls.py` reads the text relocations of the objects: calls between modules, addresses taken and the data tables of function
pointers.  `tools/kcalls.py --propose` searches (local search, fixed seed) for a distribution with few call sites through thunks under a
limit of 30,000 bytes for the base and 22,000 for an overlay.  Fixed in the base: `kern_synch`, `kern_clock`, `ufs_bio`, `tty`,
`subr_prf`, `vm_swap`, `vm_swp` and all machine dependent objects.  The result stands in `conf/Make.z8unix`.

*Measured:* 138 of 1,860 call sites go through a thunk; 170 thunks.  The distribution does not follow subjects (for example
`init_main` is in overlay 1).  After M3.5 `sys_inode` was moved by hand: a new proposal would also move the clists (`tty_subr`,
used by interrupts) out of the base; it is still to be searched again.

## Depth of the return stack

A thunk entry uses one of the 64 entries of the return stack in the u page.  `kcalls.py` computes an upper bound over the call graph:
calls through pointers are listed by hand (`INDIRECT`: which table or functions each calling function can reach; a new indirect call
without an entry is an error), the functions still to be written are listed with what they are expected to call (`FUTURE`, *assumed*),
and a recursion counts every function of the cycle once.

| chain | entries at most |
|---|---|
| from `main`, `trapc`, `panic` | 27 |
| from an interrupt (`hardclock`, console, `biodone`) on top | 25 |
| sum | 52 of 64 |

This answers question 2 of `design.md`, section 8: interrupts are accepted at level 0 only and every handler runs with VIE off, so one
interrupt comes on top of a system chain.  `trapc()` checks the top of the return stack and the pattern at the bottom of the kernel stack
(`stkcheck()`, also in `swtch()`) and panics.  *Measured* on the whole machine with the programs of `tests/test_kernel_measure.py`: at most
1,774 of 2,672 bytes of kernel stack (898 free) and 4 return stack entries; with the disk driver and its interrupts
(`tests/test_md_root.py`) 1,908 bytes (764 free) and 5 entries.

## The handler

`kov` and `kovret` are in `sys/z8001/mch_csv.s`; `_setjmp` (`mch_xxx.s`) and `resume`/`longjmp` (`mch_map.s`) keep the top of the return
stack in the label.
`u.u_kovsp` (new in `struct user`) points one past the newest entry; the start code sets it to `MM_KRETSTACK` (the creation of processes of M3.4 must
do so too).  *Measured* on the board model (`tests/test_kernel_kov.py`): calls base, overlay 1, overlay 2, base and `setjmp` /
`longjmp` across three overlays give the right results with a vectored interrupt before every instruction, whose handler calls into
overlay 3.  Counter-check: an entry that is filled before it is reserved is lost.

## Boot and start

The boot program (`sys/z8001stand/boot.s`, `DIR/boot`) is what `M8KBOOT` loads to physical 0 in place of the MUTOS kernel; the U880
program is unchanged.  Its contract with `start` is `sys/z8001/bootcon.h`, used by both:

| what | where |
|---|---|
| exec header and overlay header of `unix` (48 bytes) | physical EC00 |
| base and overlays, each at a page boundary | physical 10000 on |
| the data of the kernel | behind the text; moved to 0000, BSS cleared to B000 |
| r2 | first free physical page |
| r3 | pages of memory (256 or 1,024) |
| r4 | boot device: `makedev(5, unit * 8)`, 0 for a kernel that was in memory |
| the table of M8KBOOT (40 bytes) | copied from physical EB80 to 0x300 of the data |
| r5 | physical page of the u page of process 0, mapped at F000 |

The boot program moves itself (its first 4,096 bytes) to B000, checks the mapper (without one: message
`BSD 8000: no mapper, halted`), reads the kernel from the disk (below), checks the header, writes all 512 entries of
context 0, switches MAPEN and PROTEN on and jumps to `start` in segment 0.  It and `start` execute `MSET`: the U880 gets
the bus for a mailbox access only while MO of the U8001 is active (`mailbox.md`).

### From the disk

M8KBOOT loads the file `MUTOS.SYS` of the CP/A system disk to physical 0, so `DIR/boot` (its text and data, without the
a.out header) is put there under that name.  At 023EH it carries the string `MUTOS-PLUS BSD8000 4`: M8KBOOT accepts a
root on a GIDE drive only for a kernel that says so.  In the patch block of M8KBOOT set the root unit 4, the CP/A drive
of its GIDE head and disk type 4 (`tools/gide211.py m8kboot`).  The root drive is written with `tools/gide211.py put`
from an image of `tools/fs211.py` of at most 5,952 blocks, with the mark in sector 1 (`mailbox.md`, "Disks").

`load.c` is compiled for the boot program itself (stand alone, without the PL500 stand library).  It takes the root unit
from the table of M8KBOOT, reads the super block and `/unix` of partition a through the mailbox (polled), and puts the
header to EC00 and the rest from 10000 on.  Of `sys/pdpstand` it has the form of `openi()`, `dlook()` and `sbmap()`
(direct and single indirect blocks only, a kernel has at most 156 KB); there is no prompt and no choice of another
file: the console of the boot program would need a second mailbox driver.  Each message halts the machine:

| message | when |
|---|---|
| `BSD 8000: no mapper, halted` | no EM1024 mapper (`boot.s`) |
| `BSD 8000: disk read error, halted` | the U880 reports an error three times |
| `BSD 8000: no file system on the root disk, halted` | the super block is not one of 2.11BSD |
| `BSD 8000: bad block number on the root disk, halted` | a block outside the file system |
| `BSD 8000: bad directory on the root disk, halted` | a directory entry without a length |
| `BSD 8000: no file /unix, halted` | |
| `BSD 8000: /unix: wrong magic, halted` | magic, a size over its limit, or a file shorter than its header says |
| `BSD 8000: no kernel, halted` | the header in memory is not one of a kernel (`boot.s`) |

Tests put a kernel into memory with the debugger (`tests/kboot.py`): they set the word 0x5AA5 at EC30, and the boot
program clears it and reads no disk.

*Measured* (`tests/test_boot.py`, the whole machine with the GIDE card): start from the disk with 1 MB and 4 MB, also
with random memory; `/unix` in an indirect block of the root directory; every message of the table but "bad directory"
and "no kernel"; counter-checks.  Not measured: the guest `make` of `z8001stand/Makefile`, floppy roots.

`start` (`mch_start.s`) builds the stacks and the u page of process 0, calls `main()` and enters user mode with the program of process 1
(`icode`).  The vectors are the first bytes of the text (`scb.s`), so the PSA pointer is 0.

*Measured* (`tests/test_kernel_start.py`, the whole machine; `tests/test_kernel_mch.py`, board model): start with 1 MB and 4 MB, with
random memory and mapper (3 seeds) and after a reset; 50 Hz within 1 percent, also with level 7 held again and again; console output and
input; without a mapper the message.

### Root, swap and `/etc/init`

`main()` calls `mdroot()` after `startup()`, opens the swap partition and mounts the root; only then does it print the memory
lines.  The boot device of a disk start gives root `md4a`, swap `md4b`.  A kernel that was put into memory has boot device 0:
root and swap stay the compiled `md0a` and `md0b`, a floppy has no partition b, and the start ends as PL500 does with
`panic: swsiz`.

`/etc/init` of PL500 goes to single user mode, because its argument (`00000`, from `icode`) does not begin with `-`, and runs
`/bin/sh` on the console (*measured*: `tests/test_md_single.py`).  Multi user mode has not been tried.

`sync()` of PL500 (`ufs_subr.c`) skips a file system in which no block or inode was allocated or freed since the last sync
(`fs_fmod`): data appended within a block that the file already has stays in the buffer cache until something else allocates.
Seen with the last status line of the tests; left as it is.

Not done: the real time clock is not read; of the loader table of `M8KBOOT` only the units of the disks are used; `boot()` can
halt, not restart.

## Stubs

`design/stubs.txt` names every stub with the package that replaces it (M5.3).  `tests/test_stubs.py` keeps the list equal to
`stubs.c` and checks that nothing of `design/pdp_functions.txt` marked keep or rewrite is lost.
