# Building the kernel (M3.2)

The kernel of BSD 8000 configures, compiles and links.  It does not run: everything that M3.3 to M3.5 write is a stub that calls
`panic()` with its name.

## How to build

```
./mk kernel [-o DIR] [-j N] [--no-cache]        # -> DIR/unix, default work/kernel
```

`tools/kbuild.py` copies the sources it needs to `DIR/src` (the layout of `/usr/src`), runs `conf/config BSD8000` there, reads the object
lists, options and link command from the Makefiles that `config` wrote, compiles with stage 2 of the tool chain under `m8krun`, links
with `ld -X -i -k` and runs `checksys`.  `config` is never run in the source tree: it writes `sys/h/localopts.h`, the link `sys/machine`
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
| base | 28,260 + 145 thunks of 12 bytes = 30,000 | 32,768 | 40,960 | 10,960 |
| overlay 1 (segment 5) | 19,860 | 20,480 | 24,576 | 4,716 |
| overlay 2 (segment 6) | 13,072 | 16,384 | 24,576 | 11,504 |
| overlay 3 (segment 7) | 21,712 | 24,576 | 24,576 | 2,864 |
| data + BSS (from 0000) | 4,948 + 16,280 = 21,228 | | 45,056 | 23,828 |

`checksys` refuses a base over 40 KB, an overlay over 24 KB, a fourth overlay and data and BSS above B000.

### What is still missing (*assumed*)

Start, traps and system calls, copy routines, process switch and windows, the console and the disk interrupt have to be in the base or are
called often: about 8 KB, which leaves about 3 KB of the base.  `startup`, memory devices, signal frames and the floating point emulation
(1,968 bytes assembled, *measured* with the emulator of MUTOS-plus) can go into the overlays, about 6 KB of the 19 KB that are free there.
The limit that needs watching is the base; modules of the base list below can move to overlays 1 and 2.

## Which module is where

`tools/kcalls.py` reads the text relocations of the objects: calls between modules, addresses taken and the data tables of function
pointers.  `tools/kcalls.py --propose` searches (local search, fixed seed) for a distribution with few call sites through thunks under a
limit of 30,000 bytes for the base and 22,000 for an overlay.  Fixed in the base: `kern_synch`, `kern_clock`, `ufs_bio`, `tty`,
`subr_prf`, `vm_swap`, `vm_swp` and all machine dependent objects.  The result stands in `conf/Make.z8unix`.

*Measured:* 87 of 1,732 call sites go through a thunk; 145 thunks.  The distribution does not follow subjects (for example
`init_main` is in overlay 1); it is to be recomputed when M3.3 to M3.5 have added code.

## Depth of the return stack

A thunk entry uses one of the 64 entries of the return stack in the u page.  `kcalls.py` computes an upper bound over the call graph:
calls through pointers are listed by hand (`INDIRECT`: which table or functions each calling function can reach; a new indirect call
without an entry is an error), the functions still to be written are listed with what they are expected to call (`FUTURE`, *assumed*),
and a recursion counts every function of the cycle once.

| chain | entries at most |
|---|---|
| from `main`, `syscall`, `trap`, `panic` | 23 |
| from an interrupt (`hardclock`, console, `biodone`) | 21 |
| sum | 44 of 64 |

This answers question 2 of `design.md`, section 8, for one interrupt.  Two interrupts nested in each other on top of the deepest system
chain would give 65 by this bound, which is loose (the deepest paths go through `sync` and the tty tables in one large cycle); it has to
be checked again when M3.3 fixes the interrupt priorities.  `kov` does not check for overflow.

## The handler

`kov` and `kovret` are in `sys/z8001/mch_csv.s`; `_setjmp` and `_longjmp` in `mch_xxx.s` keep the top of the return stack in the label.
`u.u_kovsp` (new in `struct user`) points one past the newest entry; **the start code and the creation of processes of M3.3 must set it to
`MM_KRETSTACK`**.  *Measured* on the board model (`tests/test_kernel_kov.py`): calls base, overlay 1, overlay 2, base and `setjmp` /
`longjmp` across three overlays give the right results with a vectored interrupt before every instruction, whose handler calls into
overlay 3.  Counter-check: an entry that is filled before it is reserved is lost.

## Stubs

`design/stubs.txt` names every stub with the package that replaces it (M3.3, M3.4, M3.5, M5.3), the variables they fill, and the places of
`sys/sys` that compile but do nothing useful before M3.4 (user addresses, mapping registers, the window of segment 5).
`tests/test_stubs.py` keeps the list equal to `stubs.c` and checks that nothing of `design/pdp_functions.txt` marked keep or rewrite is
lost.
