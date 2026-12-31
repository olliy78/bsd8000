# Memory of the kernel (M3.4)

What is implemented and measured.  The decisions are in `design.md`, sections 3 to 5.

## Files

| file | what |
|---|---|
| `sys/z8001/mch_map.s` | writes the mapper: windows SEG5 and SEG6, the 32 words of the user, copying, `resume()` |
| `sys/z8001/mmu.c` | `mapin`, `copy`, `clear`, `copyin` and the like, `fmove`, `/dev/mem` |
| `sys/sys/kern_mman.c` (z8001 part) | `estabur`, `sureg`, `choverlay`, `grow` |
| `sys/sys/subr_rmap.c` | `coremap` gives whole pages |
| `sys/z8001/machdep2.c` | `startup()` |

## Windows

* SEG5 and SEG6 are entries of the data pages B, C and D of the segments 0, 5, 6 and 7.  A variable holds what each shows; it is compared
  first, so a change that changes nothing writes nothing.  The normal state of SEG5 is invalid.
* `mapin()` returns SEG5 plus the offset of the 1 KB buffer in its page.
* `savemap()` keeps SEG5 and SEG6, `restormap()` puts them back.

## Copying

* Between physical pages (`copy`, `clear`, `copyv`): the data page 0 of the segments 3 and 4, at most 512 bytes with interrupts off.
* Between kernel and user data: segmented `ldir` to segment 1; a segment trap goes to `u_nofault`, the result is EFAULT.
* `copyin`, `copyout` and the `i` variants take even addresses only, as PL500 does; `vcopyin`, `vcopyout`, `fmove` and the byte and string
  functions take any.
* The instruction space of the user is not visible to a data access: `copyiin` and the like look up the page in the 32 words of the u page
  and copy through a window.

## The memory of a process

* `u_uisa`/`u_uisd` hold 16 pages of text and 16 of data in clicks, as PL500 holds eight segments of each.  `sureg()` turns them into the
  mapper words at F400 and writes the changed ones.  Without separate I and D both halves are equal.
* The stack ends at FFFF, its lowest page has the warning bit: the first access to it is done and then `grow()` adds a page below.  One page
  stays free between data and stack (`estabur()` refuses otherwise).
* The overlay table of the process stands at F440 for the short way of `sc #255` in `mch_trap.s`.

## The fault word of the mapper

Segment in bits 4 to 7, address bits 12 to 15 in bits 0 to 3, bit 8 set, bit 9 read, bit 10 instruction space.  Bits 11, 12 and 13 are the
valid, write and warning bits **of the page**, not the kind of the violation: an access was refused when the page is not valid, or it wrote
and the page is not writable.  (*Measured* on the emulator; `trap.c`, `FLT_REFUSED`.)

## Process switch

`resume(click, label)` (also the `longjmp(u, env)` of PL500) runs with interrupts off and without a stack: it maps the u page of the other
process into the four kernel segments, restores the registers of the label and the return stack of the overlays.  `swtch()` calls `sureg()`
afterwards, as in PL500.

## Raw transfers and `/dev/mem`

* `physio()` (`vm_swp.c`) takes the physical address of the first page of the user buffer from the mapper word of the user
  data and relies on data and stack being contiguous in physical memory.  The word must be shifted unsigned: bit 15 is
  bit 7 of the page number.  (M3.4 shifted an `int`, so a raw transfer of a buffer from 512 KB on went to wrong memory on
  the 4 MB board; found by `tests/test_md_root.py`, corrected with M3.5.)  `md.c` hands that address to the U880; a sector
  that lies across a boundary of 64 KB goes through a buffer in the kernel and `copyv()` (`mailbox.md`, "Disks").
* The data of the kernel lie at physical 0, so an address of `/dev/kmem` is the same in `/dev/mem`.
* *Measured* with the real driver (`tests/test_md_root.py`): raw transfers from six processes with buffers that are not
  aligned to a sector, both directions through the bounce buffer; writes through `/dev/mem` and `/dev/kmem`; swapping on
  `md4b` with more processes than memory holds.

## Testing without a disk driver

`tests/kmem.py` builds a variant of the kernel with `tests/data/kernel/md.c` in the place of the disk driver: root file system at physical
200000, swap behind it, the map of memory limited to the 2 MB below (the file takes the place of `sys/z8001/md.c`).  The root is made with `tools/fs211.py`; `/etc/init` of the tests
(`tests/data/kernel/init.c`) runs the programs listed in `/etc/tests`.  The debugger loads the root **after** the kernel has started: the
program of the U880 (`mutoscpa`, `INIT_NSEG`) tests the size of the memory and writes into the word EBA8 of its segments, 20EBA8 among them.

| test file | what |
|---|---|
| `test_coremap.py` | host: the real `subr_rmap.c` against a model; the mapper words of `estabur`/`sureg`/`choverlay` for every format |
| `test_kernel_memboard.py` | board model: copy, window and switch routines, an interrupt before every instruction |
| `test_kernel_memory.py` | whole machine: fork, vfork, wait, pipes, exec of every format, EFAULT, brk, stack, shared text, overlays |
| `test_kernel_memfull.py` | more processes than memory holds: swapping, afterwards everything is free again |
| `test_kernel_bsd.py` | the programs of `tests/data/bsd` (written for `m8krun`) |
| `test_kernel_measure.py` | times and stack depths |

## Differences to `m8krun`

The list is `DIFFERENT` and `EDITS` of `tests/test_kernel_bsd.py`.  In each case the kernel does what PL500 does.

## Times and stacks (*measured*)

At the clock of the emulated machine (2.4576 MHz, `tests/test_kernel_measure.py`):

| what | time |
|---|---|
| system call | 996 us |
| `sc #255` (overlay change of a user program) | 214 us |
| `fork` + `exit` + `wait` | 60.4 ms |
| `vfork` + `exit` + `wait` | 63.9 ms |
| `exec` | 96.1 ms |
| process switch | 9.7 ms |
| `putc` + `getc` of one character into an empty clist (a `cblock` taken and freed) | 1.43 ms |

Deepest point of all runs: kernel stack 1,774 of 2,672 bytes (898 free, so one u page is enough, design section 5), return stack 4 of 64
entries.  With the real disk driver (`tests/test_md_root.py`): kernel stack 1,908 bytes
(764 free), return stack 5 entries.
