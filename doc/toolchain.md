# The tool chain (plan M1.4)

## Stages

| Stage | Built by | Linked with | Runs under |
|---|---|---|---|
| 1 | the MUTOS seed tools (`tc.Toolset.stage1()`) | the MUTOS seed libc and the compat modules of `lib/libc/z8001/seed` | `m8krun --abi mutos` |
| 2 | stage 1 | the libc of 2.11BSD that stage 1 built | `m8krun --abi bsd` |
| 3 | stage 2 | the libc of 2.11BSD that stage 2 built | `m8krun --abi bsd` |

Stages 2 and 3 are `cc`, `cpp`, `c0`, `c1`, `c2`, `as`, `ld`, `nm`, `ar`, `ranlib`, `size`, `strip` and `mkerrlst`, plus `crt0.o`,
`mcrt0.o`, `libc.a` and `syserrlst`, which the stage's `mkerrlst` writes: `strerror()` of 2.11BSD reads the messages from
`/etc/syserrlst` and says "Unknown error: N" without it.
They are compiled as their `Makefile`s of PL500 do it (`-O`, the headers of this tree, separate I and D, `-Dz8001`): no compat modules, no
`libz.a`, no bootstrap edits, no seed headers.  The command succeeds only when all 17 files of stage 2 and stage 3 are equal byte for byte.

Still different from the `Makefile`s of PL500:

* `as_y.c` and `as_tab.c` of `as` are compiled without `-O`: `c2` stops with "out of space" on the parser.  This is a limit of `c2`, not of
  the seed.
* `c1` is linked with separate I and D (`-i`), not `-n`.  Its code templates are converted on the host by `tools/cvopt.py`.
* `libc.a` with its table of contents is written by `tools/aout.py` (no dates, owner 0, mode 0644), not by `ar` and `ranlib`: those would
  record the clock and the owner.
* Small differences in shared files under `z8001` that stage 1 needed remain and do no harm: `include_next` and `warnings` of `cpp.h` keep
  their short names, `cpp` creates its output with `creat`.  `cc` uses `fork` instead of `vfork` in stage 1 only (`-DMUTOS_SEED`).

## Use

```
./mk toolchain [-o DIR] [-j N] [--no-cache]          the same as python3 -I tools/tc.py toolchain
```

`DIR` (default `work/toolchain`) becomes a root directory of the guest:

| Path | Contents |
|---|---|
| `bin/` | `cc`, `as`, `ld`, `nm`, `ar`, `size`, `strip` |
| `usr/bin/` | `ranlib`, `mkerrlst` |
| `etc/` | `syserrlst` |
| `lib/` | `cpp`, `c0`, `c1`, `c2`, `crt0.o`, `mcrt0.o`, `libc.a` |
| `usr/include/`, `usr/lib/`, `tmp/` | the headers of this tree; empty |
| `toolchain.txt` | the summary: result of the comparison, text, data, BSS, bytes and sha256 of every file |
| `build/` | the objects of the three stages (not part of the installation) |

The exit status is 1, and nothing is installed, when stage 2 and 3 differ; 77 when the emulator project or the seed disk is missing.
An earlier installation in `DIR` is overwritten file by file, not removed.

```
cd work && ../work/m8krun-*/m8krun --abi bsd -r toolchain -m /w=. -- /bin/cc -O -o hello hello.c
```

From Python: `tc.build_toolchain()` (all stages), `tc.Toolset.stage2()` (the tools of stage 2 as a `Toolset`, for tests and later packages).
The default of the existing tests is still stage 1.

## Reproducibility

Two builds without the cache, from trees at different paths into different directories, give identical files (`tests/test_toolchain.py`,
`test_two_builds_without_cache_are_identical`); no installed program or library holds a path of the host.  What could get into an output and
why it does not:

* dates, owners, modes of archive members: `tools/aout.py` writes 0, 0, 0644; the table of contents has the date `0x7fffffff`;
* file names: every pass runs in a private directory and sees its input under a fixed or its own base name;
* order: compilations run in parallel, but their results are collected in the order of the module lists;
* the preprocessor of the host is used for the bootstrap `cpp` of stage 1 only, which preprocesses the sources of the stage 1 `cpp`.

`cc` in the guest names its temporary files after its process number; the names do not get into the output.

`test_two_builds_without_cache_are_identical` takes 12 minutes on an idle machine and 26 within a loaded `./mk regress`.

One correction came out of it: c0 of PL500 copies the file name of a `# line "name"` marker into 64 characters without a limit and died with
SIGSEGV when the tree lay at a long path.  Under `z8001` the array has 256 characters and longer names are cut; the preprocessor of the host
(bootstrap `cpp`) now gets names relative to the tree.

## Differences between stage 1 and stage 2

Both stages give the same objects and programs.  What differs comes from the two libraries, and
`tests/test_toolchain.py` allows exactly this:

| What | Stage 1 (MUTOS libc) | Stage 2 (2.11BSD libc) |
|---|---|---|
| hexadecimal constants in the text of `c1` and `c2` (`%x`) | `#%FFFF` | `#%ffff`; `as` and `c2` read both, the objects are equal |
| hex column of `size` (`%lx`) | capitals | small letters, as on the PDP-11 |

`strerror()` messages are the same when `/etc/syserrlst` is there.  `tc.compile()` with the stage 2 tools mounts no `/etc`, so a system
error of a pass reads "Unknown error: N" there.

## Measured

2026-12-30, 4 parallel passes on a PC with 16 threads.  `./mk toolchain`: 6.5 minutes without the cache (`--no-cache`), 18 seconds when everything
is in it.  Sizes of the programs: `toolchain.txt`.

| Program | text | data | BSS | free above the highest break, large input |
|---|---|---|---|---|
| `cc` | 8,046 | 760 | 114 | not measured |
| `cpp` | 31,726 | 3,596 | 2,646 | 45,056 |
| `c0` | 31,662 | 4,526 | 3,472 | 27,842 |
| `c1` | 41,740 | 9,892 | 1,598 | 50,974 |
| `c2` | 18,472 | 1,970 | 4,282 | 29,282 |
| `as` | 22,382 | 13,628 | 42,054 | 8,192 |
| `ld` | 22,734 | 2,738 | 14,330 | 16,384 |
| `nm` | 10,226 | 902 | 242 | 25,600 |
| `ar` | 14,938 | 2,262 | 2,286 | 60,416 |
| `ranlib` | 13,030 | 1,138 | 258 | 35,840 |
| `size` | 6,578 | 526 | 86 | 61,440 |
| `strip` | 5,346 | 446 | 138 | 64,952 |
| `mkerrlst` | 7,900 | 2,618 | 210 | not measured |

"Free" is 64 KB less the highest `sbrk` of the data space; the stack lives in the same space.  Inputs: `sys/tty.c` preprocessed, 1,200
variables and 400 functions of 36 character names (600 and 200 for `c2` and `as`), 40 to 50 objects of the kernel.

Limits of the tools themselves, equal in stage 1 and 2: `as` "symbol table overflow" at 900 variables and 300 functions; `c2` "out of
space" at 1,200 variables (the data declarations in front of the first function), after which `cc` keeps the unoptimised text; `c2` cannot
take `as_y.c`; `ld -r` "too many symbols for a relocation word" beyond 4,096 symbols.

## Open points

* `libc_p.a` and `prof` (`cc -p` asks for `-lc_p`), `libvmf.a`, `liby.a` and the other libraries of `usr/lib`.
* `make`, `sh`, `yacc` are built for the tests only (`tests/libccmd.py`), they are not part of the installation.
* `as.y` is not regenerated: `as_y.c` is the output of the yacc of MUTOS.
* Building in the emulated machine is plan M6.1.
