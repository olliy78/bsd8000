# Size of the 2.11BSD kernel on the Z8001 (M0.6, M0.7)

*Measured* 2026-12-29 with `tools/kprobe.py`: 68 C files of `sys/sys` and `sys/pdp`, configuration GENERIC, without network, quotas,
pseudo-terminals and drivers; `c1` of M0.4.  Preprocessed with the host's `cpp` until M1.0.  Nothing has been linked or run.

## Text

| | Bytes |
|---|---|
| without optimizer | 104,474 |
| with the MUTOS `c2` | about 86,300 |

The optimizer value is only an indication: that `c2` still makes errors (M0.5).  The largest modules without optimizer are `tty.c` 10,152,
`ufs_namei.c` 7,456, `ufs_syscalls.c` 6,026 and `kern_sysctl.c` 5,412.  The kernel therefore needs overlays, as planned.

## Data space

`python3 -I tools/kprobe.py --data 2,4,6`; the tables come from the real `param.c`, with 32 buffer headers and the clists outside:

| Users | 2 | 4 | 6 |
|---|---|---|---|
| data, BSS and common variables of the modules | 4,410 | 4,410 | 4,410 |
| `param.c` (tables and data) | 11,280 | 13,572 | 15,848 |
| drivers, assembler data, objects shared with the U880 (*assumed*) | 5,632 | 5,632 | 5,632 |
| u area with kernel stack, windows (*assumed*) | 16,384 | 16,384 | 16,384 |
| **to spare of 64 KB** | **27,830** | **25,538** | **23,262** |

Gate G0 asks for 4 KB at least.  `struct user` has 874 bytes, so about 3 KB of its 4 KB page are left for the kernel stack.
The assumed values are in `ALLOWANCE` in `tools/kprobe.py`; M2.2 and M3 replace them.

## Changes to the sources

* `h/types.h`: `label_t` for the Z8001 has 10 words: pc, r8 to r15, overlay number.
* `kern_fork.c`: the parent returns one instruction further, as on the PDP-11 (`doc/syscall.md`).
* `kern_clock.c`: `hzto` is limited to 16 bits.  `syscalls.c`: the names are left out.

The modules in `sys/pdp` were compiled unchanged, to get their size; their contents (mapping registers, traps) are replaced in M3.

## Names

With 8 significant characters, as `c1` writes them today, 8 groups of names become equal, among them `copyout`/`copyoutstr` and 13 `sysctl_`
functions.  With 16 characters there are none.  The kernel cannot be linked before M1.1.
