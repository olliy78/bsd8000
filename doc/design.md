# The machine-dependent part of the kernel (M2)

State 2026-12-30: approved by the owner (gate G1).  Nothing of it is implemented yet.  Marks: *measured*, *doc* (source or document of mutos8k), *assumed*.
Machine-readable parts: `design/pdp_functions.txt` (M2.1) and `design/memory.json` (M2.2), checked by `tests/test_design.py`.
Already fixed elsewhere: system calls and signal frame (`syscall.md`), formats and overlays of programs (`object_format.md`), network (`net_supervisor.md`).

## 1. Decisions in short

1. The kernel runs non-segmented, text and data separate, in segment 0; the running process is always segment 1.  As in MUTOS-plus.
2. **A kernel overlay is a system segment** (5, 6, 7).  The same base text and the same data are mapped in 0, 5, 6 and 7; pages A to F of the text differ.
   The current overlay is the segment of the PC.
3. Clicks stay 64 bytes as in PL500 (`memaddr` of 16 bits reaches exactly 4 MB); memory is handed out in pages of 4 KB.
4. `spl0` allows interrupts, every higher level forbids all of them; the number goes to the U880 as well (section 7).
5. All disk, console, printer and clock access goes through the messages of the U880 side, unchanged.
6. The kernel stack has 2,672 bytes, 624 more than in PL500; a second page stays reserved.

## 2. Functions of `sys/pdp` (M2.1)

`design/pdp_functions.txt` names a decision for each function: keep, rewrite, drop, or with the network.  `sys/pdpuba` (UNIBUS drivers) is not carried over.
The new directory is `usr/src/sys/z8001`, parallel to `sys/pdp`.  Changes in `sys/sys` stay under `#ifdef z8001`; these files touch mapping registers
or a fixed window and need them: `init_main.c`, `kern_mman.c`, `kern_subr.c`, `kern_sysctl.c`, `vm_swap.c`, `vm_swp.c`, `ufs_mount.c`, `tty_subr.c`, `subr_log.c`.

## 3. Kernel overlays

The text is about 87 KB with `-O` without drivers and assembler (*measured*, `kernel_sizes.md`), so it does not fit into 64 KB.  PL500 uses up to 15 overlays of
8 KB in one mapping register, a number in every trap frame, and `csv` saves it in every stack frame.

Here each overlay has its own system segment number.  Non-segmented code uses the segment of its PC for all accesses, so all data pages must be the same in the
kernel segments.  Then:

* an overlay switch is a jump: no mapper access, no trap;
* traps and interrupts start in segment 0 and return with `iret` to the right overlay by themselves; the number is nowhere in a trap frame;
* interrupt code may call functions in overlays.  The rule of `ovcheck.py` is needed for speed only.

A thunk in the base (`ld r4,#function; ld r1,#segment; jp kov`) and the handler keep return address and segment of the caller in a **return stack in the
u page** (4 bytes per entry), not in the frame: arguments, `csv` and `cret` stay as they are.  An entry is reserved before it is filled and read before it is
released, so an interrupt may use the stack at any point.  `setjmp` stores its position and the segment; `resume` changes it with the u page.

*Measured* with `doc/experiments/kernel_overlay` on the board model with the netlist model alongside (`NETZ=1 EM_NETZ_ZEIT=lang,mhz=8 ./ovseg`):

| | |
|---|---|
| base -> overlay 5 -> overlay 6 -> base | right result, 0 deviations, 0 timing violations at 8 MHz |
| interrupt at each of the 94 instructions, its handler calls overlay 6 as well | 94 taken, 94 counted, 0 wrong results |
| additional cost of an overlay call with return | 277 cycles: 69 us at 4 MHz, 35 us at 8 MHz |
| counter-check: segment 6 with another u page | wrong results, program lost |

Price: an entry for a data page that changes (windows, u page) is written once for each kernel segment, four words instead of one.

`ld` has to make these thunks (option for the kernel, `-k`); the handler of programs stays.  The split: base 40 KB, three overlays of 24 KB, 112 KB in all.
These are limits: the overlays begin behind the base rounded to 4 KB (M3.2: at 8000H), so the start code maps by the sizes in the file header.
Base: traps, copy routines, `kern_synch`, `kern_clock`, `ufs_bio`, the mailbox drivers, `tty`, `subr_prf`, `vm_swap` (*assumed*, to be chosen by call counts in M3.2).

## 4. Memory (M2.2)

Data space of the kernel segments (`design/memory.json`):

| Address | Contents |
|---|---|
| 0000 to 03FF | word 0006 (message address for the U880), messages and buffers that the U880 reads |
| 0400 to AFFF | data and BSS, 43 KB; estimated need with 6 users 25.9 KB (*measured* tables, *assumed* drivers) |
| B000 to CFFF | window `SEG5`, 8 KB: buffers, inode times, name cache, mount table |
| D000 to DFFF | u page of another process |
| E000 to EFFF | invalid; reserve for the stack, a stack overflow traps here |
| F000 to FFFF | u page |

* **Physical:** kernel data in the first 64 KB, 1:1, because the U880 writes there by physical address; text from 64 KB on (pages 10 to 2B), then the u page of
  process 0, then the `coremap`.  216 free pages with 1 MB, 984 with 4 MB (*calculated*, before buffers and clists).
* **Pages:** every piece of the `coremap` begins at a page boundary and has whole pages.  `mapin()` returns `SEG5` plus the offset in the page.
  Tables that PL500 allocates in small pieces (one `struct xmount` for each mount, messages) share one page.
* **Process:** u page, data and stack as three pieces, shared text as a fourth, as in PL500 and in MUTOS-plus.  Between data and stack is an invalid gap.
* **Copying:** pages through segments 3 and 4 with `ldir`; user data by segmented access to segment 1.  A bad address ends at `nofault`, which stands in the u page.
* **Segment 2** belongs to the network and stays invalid without it.  Context 0 only.  All 512 entries are written before MAPEN, as memory and table are random after power-on.

### Clicks and pages (added for M3.4)

* **`coremap` only:** `malloc` rounds the size up to a page; `mfree` gives back from the first page boundary at or behind the address to the page
  boundary at or behind the end.  So the tail that `expand` returns when a process shrinks and a whole piece are both freed exactly.  `swapmap` stays in its own units.
* **Data:** the size stays in clicks.  The rest of the last page is reachable for the program; it is zero when the process gets the page.
* **Stack:** it ends at FFFFH, so its size is always a whole number of pages: `exec` and `grow` round up, `SSIZE` and `SINCR` are one page.
* **Windows:** a variable holds what each window shows; it is written before the mapper, so an interrupt between the writes restores the right state.
  The normal state of `SEG5` is invalid: an access without mapping traps instead of reading something else.
* **`resume`:** changes the u page and with it the stack in all four kernel segments, with interrupts off, from the base, without using the stack.
  The mapper words of segment 1 are written by `sureg`, which `swtch` calls as in PL500.

### Start (added for M3.3)

`M8KBOOT` loads one file of at most 60,288 bytes to physical address 0 (*doc*, `cpa.md` of MUTOS-plus); the kernel has about 122 KB.  So it loads a
boot program, as on the PDP-11, and the U880 side stays unchanged.  The boot program (`sys/z8001stand`, parallel to `sys/pdpstand`):

1. moves itself above the data of the kernel (B000 to EB7F), checks that a mapper is there, and stops with a message otherwise;
2. gets the kernel: base and overlays to physical 10000 on, each at a page boundary; the data to a staging place behind them.
   In M3.3 the test puts them there, from M3.5 on they are read from `/unix` of the root file system;
3. moves the data to 0000, clears BSS, writes all 512 mapper entries of context 0, switches MAPEN and PROTEN on and jumps to `start` in segment 0;
4. passes the first free physical page, the number of pages of memory and the boot device in registers.  `start` relies on nothing else.

*Measured* (M3.3): boot program and `start` have to execute `MSET`; the U880 gets the bus for a mailbox access only while MO is active
(`mailbox.md`).

## 5. u area and stack (M2.3)

| Address | Contents |
|---|---|
| F000 | `struct user`, 874 bytes (*measured*), 1,024 reserved |
| F400 | 32 mapper words of the process |
| F440 | table of the user overlays for the fast path of `sc #255` |
| F490 | return stack of the kernel overlays, 64 entries |
| F590 to FFFF | kernel stack, 2,672 bytes |

* `u_uisa` and `u_uisd` stay as prototypes in clicks, sixteen pages each for text and data; `sureg()` makes the mapper words from them.
* **Overflow:** the lowest words of the stack hold a pattern; `swtch()` and the end of each trap check it and panic.  Below the u page is an invalid page.
* **Depth:** MUTOS-plus uses 332 bytes at most (*doc*).  2.11BSD goes deeper (`namei`, `sysctl`); measured in M3 with a filled stack.
  If fewer than 256 bytes stay free, page E becomes part of the u area (8 KB per process).  *Measured* (M3.4, the programs of `tests/test_kernel_measure.py`): 898 bytes stay free.
* `KScall` of the network shares this stack; its 3,072 bytes (`net_supervisor.md`) need the second page.  That is decided with the network.

## 6. Interfaces (M2.4)

* **Trap frame** (`machine/reg.h`), from the lowest address: r0 to r14 of the interrupted program, its stack pointer, identifier, FCW, PC segment, PC.
  `u.u_ar0` points to r0; `R0` to `R7`, `SP`, `PC`, `PS` in `reg.h` are indices into it.  `ptrace` writes registers, PC and the condition flags only.
* **System call:** `sc #n`: number in the low byte of the identifier; order of actions as in `syscall()` of PL500.  `sc #255` has a fast path of its own.
* **Traps:** privileged or illegal instruction SIGILL (`sc` of another kind SIGEMT); segment trap SIGSEGV, or growth of the stack for a warning page;
  extended instruction: floating point emulation; the parity trap does not exist.
* **`copyin` and the like:** in system mode a segment trap with `nofault` set goes to that address.
* **Core file:** u page (4 KB) as one piece, then data, then stack.  `adb` finds the registers at `u_ar0`.
* **`vfork`:** as in PL500 the child borrows data and stack; the u page is its own.
* **`ptrace`:** request 4 writes into a private copy of the text.  `fetchi` and `fperr` stay `nosys`.

## 7. Interrupt levels (M2.5)

There is no priority logic in the hardware (*doc*, `low.s` and `mutoscpa.mac` of MUTOS-plus): the level in bits 0 to 2 of the latch at port 80H is a request to
the program of the U880, which posts a vector only when the level is below that of its message (tty 4, disk 5, clock 6).  A vector posted before the level was
raised still arrives.  What really holds it back is the VIE bit of the FCW.  MUTOS runs the whole kernel with VIE off and opens it in `idle()` and in user mode only.

Decision:

* **Level 0: latch 0, VIE on.  Every level above 0: latch n, VIE off.**  So an interrupt never interrupts another one, and the kernel can be interrupted at `spl0`,
  as PL500 expects.  This is new against MUTOS and has to be proved in M3.3 with an interrupt at every instruction of `spl` and `splx`.
* Raising: VIE off first, then the latch.  Lowering to 0: latch first, then VIE on.
* The clock loses no tick meanwhile: the U880 counts them and reports the count (*doc*).  `hardclock` is called once for each.

| PL500 | Level | Meant to hold back |
|---|---|---|
| `spl0` | 0 | nothing |
| `splsoftclock` | 1 | software clock |
| `splnet` | 2 | network code called on the way out of traps |
| (console, terminals) | 4 | |
| `splbio`, `splimp`, `spltty` | 5 | disk, printer, floppy, terminals |
| `splclock` | 6 | clock |
| `splhigh`, `spl7` | 7 | everything |

The routines return the old level and `splx` restores it; the `sed` scripts of `conf/spl` are not needed.  The U880 has no software interrupts:
`softclock` and the network run on the way out of a trap when the level falls to 0, as PL500 does for `knetisr`.

## 8. Questions of G1

1. A crash in the network code stops the system, as on the PDP-11.  Accepted by the owner on 2026-12-30.
2. 64 return stack entries: enough for one interrupt over the deepest call chain?  *Assumed*; counted in M3.2 from the call graph.
3. The clock has 50 Hz here; `LINEHZ` 50.

## 9. What would overturn it

* Base larger than 40 KB: other split (page boundary moves), or a fourth overlay (segment 8 and 6 more pages).
* Data beyond AFFFH: fewer inodes, or the `proc` table behind a window as in PL500 (`REMAP_AREA`).
* Stack beyond 2,672 bytes: page E.
