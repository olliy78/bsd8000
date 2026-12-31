# BSD 8000: porting 2.11BSD PL500 to the Z8001 with the EM1024 MMU

**Status:** approved by the owner on 2026-12-29; work packages carry their state in section 5.

Marking: *measured* = read or measured in the sources; *assumed* = to be checked; *decision* = proposal, open to change.

## 1. Goal

- A multi-user 2.11BSD for the robotron A5120.16, as close to the original as the hardware allows.
- **Done means:** boots from the GIDE disk, several logins, `csh` with job control, `vi`, `fsck`, and the system rebuilds its own kernel and compiler.
- Required: EM1024 with mapper, at least 1 MB, GIDE disk. No EM256, no diskette system.
- Not in the first release: networking, quotas, INGRES, Fortran, Pascal.
- MUTOS-plus continues on its own plan. This project takes from it but does not hold it up.

## 2. Ground rules

- `211bsd` holds original sources only. Z8001 code goes next to PDP-11 code: `sys/z8001` beside `sys/pdp`, `lib/libc/z8001` beside `lib/libc/pdp`.
- Shared files change as little as possible, under `#ifdef z8001` where behaviour differs, so later patch levels still merge.
- Parts from mutos8k are copied once, with the commit they come from, and then live here.
- The emulator and the DiskTool stay in a5120emu and are called, never copied.
- Every change has a test that fails without it. Host tests first, guest tests for whatever needs the machine.
- Documentation, code and commit messages are in English. *Decision*

## 3. Starting point

### 3.1 What 2.11BSD brings (*measured* in PL500)
- Kernel: about 37,000 lines in `sys/sys` and `sys/pdp`. `sys/pdp` has 9,800 lines, a good half of them assembler, including network and PDP-11 device support we do not need.
- The kernel is already linked with overlays: `Make.sunix` sorts the modules into a base and numbered overlays.
- Buffers, clists and the name cache live **outside** the kernel data space and are reached through a movable 8 KB window (`mapin`/`mapout`, `mapseg5`). This suits the mapper well.
- Tables follow `MAXUSERS`. With 6 users: 52 processes, 32 texts, 96 inodes, 96 files, 22 callouts.
- User programs: separate I/D, up to 15 overlays, 30 open files, 5,120 bytes of `exec` arguments.
- libc has 59 PDP-11 assembler files. About 20 are arithmetic helpers and string routines that can start as C.
- The compiler `lib/ccom` is the Ritchie compiler: names of 32 characters, `unsigned char/long`, `void`; its own test set is in `ccom/TEST`.

### 3.2 What mutos8k brings (*measured* there)
- `c1`, `c2`, `as`, `ld` for the Z8000, from the same V7 line; `ld` links program overlays (`E831`).
- A kernel for this board: traps, context switch, three memory pieces per process, shared text, overlays, swapping, 4 MB addressing, floating point emulation.
- `m8krun`, which runs guest programs on the host. The MUTOS kernel build takes one to two minutes there instead of about 15 in the guest.
- `hostc2`, the optimizer as a host program, and `kregress`, the kernel regression method.
- The U880 side `mutoscpa` and the loader `M8KBOOT`: console, printer, clock and disks through a mailbox.

### 3.3 What the hardware gives and lacks
- 4 KB pages, separate I and D tables, valid and write protection per page, supervisor accesses mapped too, up to 4 MB.
- No supervisor mode: 2.11BSD networking runs there on the PDP-11 and needs another layout here.
- No instruction restart: an access to an invalid page cannot be repeated. The warning zone of the mapper replaces this for stack growth. `c1` touches frames over 4 KB page by page, so that none jumps over the zone.
- The board exists only in the emulator and in simulation. All results are emulator results until it is built.

## 4. Key design decisions

- **Tool chain, base text:** 2.11BSD PL500, in text and behaviour, wherever it has a program of that kind (*owner, 2026-12-29*). mutos8k supplies what is specific to the Z8000, set in under `#ifdef z8001` or in files beside the originals (table below). Foreign Z8000 compilers serve for comparison only; their licences are unclear or their model is segmented.

| Program | Base text | From mutos8k |
|---|---|---|
| `cc`, `cpp`, `c0` | PL500 | Z8001 settings only |
| `c1` | PL500 (`c12.c`, `c1.h` and most of the rest in place) | addressing, registers, code templates, output syntax |
| `c2` | to be decided in M0.5: PL500 has the V7 optimizer for the PDP-11, the one of mutos8k differs from V7 in most lines | the optimizer itself |
| `as` | mutos8k; the PL500 one is PDP-11 assembler text | all of it; options, messages and object format follow PL500 |
| `ld` | PL500 | relocation, `E8xx` magic numbers, overlay thunks |
| `nm`, `ar`, `ranlib`, `size`, `strip`, `symorder`, `symcompact`, `strcompact` | PL500 | magic numbers and byte order only |
| `adb` | PL500 | instruction printing, registers, stack trace |

- **Process model:** non-segmented, 16-bit pointers, 64 KB text and 64 KB data as on the PDP-11. Calling convention stays that of MUTOS (`csv`/`cret`, frame pointer r14, register variables r13 to r8).
- **Byte order:** native big-endian everywhere, including the file system on disk. PDP-11 disk images are therefore not interchangeable. *Decision*
- **Object format:** symbols with a string table (`n_strx`), as in PL500 `nlist.h`; magic numbers stay `E807`, `E810`, `E811`, `E831`. `nm`, `ld`, `ar`, `ranlib`, `strip` and `adb` share one definition.
- **Kernel text:** a resident base plus overlays switched by rewriting mapper entries. Interrupt handlers, traps, scheduler, disk and terminal drivers stay in the base.
- **Kernel data:** one 64 KB data space. Buffers, clists and name cache stay outside and are reached through page windows that replace segment 5.
- **Click size:** `ctob`/`btoc` keep 64-byte clicks for the shared code; allocation is rounded to 4 KB pages in the machine-dependent part. To be confirmed in M2.
- **System calls:** the interface of PL500 with `sc` instead of `sys` ([syscall.md](syscall.md)), not that of MUTOS.
- **Signals:** the kernel records the overlay number in the signal frame, as in MUTOS-plus, which closes a gap 2.11BSD itself documents.
- **Disk:** `DEV_BSIZE` is 1,024 bytes, the U880 side transfers 512-byte blocks; the driver converts. One partition is one 8 MB CP/A drive at first.

## 5. Milestones

### M0: compiler probe on the host

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M0.1 | Project frame: `tools/`, `tests/`, a locator for a5120emu and `m8krun`, `./mk test`. | locator finds or reports missing parts | `./mk test` green on a clean checkout | done 2026-12-29 |
| M0.2 | Build `c0` of PL500 for the host: compiled by the MUTOS tools into a Z8000 program that runs under `m8krun`, so that its arithmetic has 16 bits; its output is a documented intermediate file. | c0 accepts known programs, rejects wrong ones with a message and exit code | c0 output of `ccom/TEST` stable over repeated runs | done 2026-12-29: text 29,696, data 4,192, BSS 3,888 bytes (`-O`) |
| M0.3 | Write down the `c0`/`c1` interface: type field (4 instead of 3 bits), new types, all operators with their numbers ([ccom.md](ccom.md)). | decoder reads every c0 output of the corpus to the last byte; operator tables of c0 and c1 compared by a test | - | done 2026-12-29 |
| M0.3a | Z8001 settings in `c0`: frame, register variables, byte position of `char` arguments, character constants (list in `ccom.md`, section 5). Added on 2026-12-29: missing in the first version of the plan. | intermediate files show the right offsets and registers; without `z8001` the output is that of the original | with M0.4 | done 2026-12-29; found a silent loss of bit fields |
| M0.4 | `c1` of PL500 with the Z8000 code generation of mutos8k: type field, `unsigned char`, `unsigned long`, `void`, unsigned division, modulus, shift and comparison. | one small program per new type and operator, expected assembler properties | results of these programs under `m8krun` | done 2026-12-29; right without optimizer, 13 of 1,181 cases wrong with the MUTOS `c2` |
| M0.5 | Decide on and correct the optimizer: the operator cases of M0.4 with `-O` must all be right. Run a set of small programs through `c0`, `c1`, `c2`, `as`, `ld` and execute them under `m8krun`; compare results with the same programs built by the host `cc`. For this probe names may still be cut to 8 characters, if collisions are reported. | name collision report | programs through c0, c1, c2, as, ld and `m8krun`, compared with the host compiler | done 2026-12-29; new `c2` on the base of PL500 |
| M0.6 | Compile `sys/sys`; record text, data and BSS per module, with and without `c2`. | list of modules that must compile, with sizes as a ceiling | assembling every module | done 2026-12-29; 68 files, `doc/kernel_sizes.md` |
| M0.7 | Estimate the kernel data space: BSS and tables for 2, 4 and 6 users, without network. | estimator checked against a hand-counted structure | - | done 2026-12-29; 23 KB to spare with 6 users |

- **Gate G0:** all test programs compute correctly; every non-network module of `sys/sys` compiles; estimated kernel data, u area and windows fit into 64 KB with at least 4 KB to spare. Otherwise the plan is revised before any kernel work. **Passed 2026-12-29** (`doc/ccom.md`, `doc/kernel_sizes.md`; part of the data space is assumed until M2.2 and M3).

### M1: tool chain

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M1.0 | `cpp` and `cc` of PL500 for the Z8001: long macro names, `#elif`, the options of 2.11BSD. Added on 2026-12-29: missing in the first version of the plan. | macro names that differ only at character 9; nested conditions; wrong input gives message and exit code | preprocessed text of `sys/sys` compared with the host preprocessor | done 2026-12-29 |
| M1.1 | String table and names of 32 characters in `c1`, `c2`, `as`; `ld`, `nm`, `ar`, `ranlib`, `strip`, `size` of PL500 for the Z8001. | object file reader and writer round trip; names that differ only at character 9, 32 and 33 | link and run programs with long names | done: `ld` and the other tools (M1.1a); `as`, `c1`, `c2` (M1.1b) (`doc/object_format.md`) |
| M1.2 | Runtime helpers: long and unsigned long arithmetic, shifts, `csv`/`cret`, overlay thunks. | each helper against host arithmetic, edge values and random values | programs using them under `m8krun` | done 2026-12-30: `doc/ccom.md`; `mcount` and floating point routines with M1.6 |
| M1.3 | Kernel link in `ld`: base and overlays, map file, a check for calls that would leave an overlay from interrupt level. | overlay map, forbidden calls, overflow of base, overlay and data | overlaid program under `m8krun` | done 2026-12-30: `doc/object_format.md`; `tools/ovcheck.py` for the map and the forbidden calls |
| M1.4 | One command builds the tool chain; output identical on repeated builds. | - | two builds in different directories are identical | done 2026-12-30: `./mk toolchain`, stage 2 = stage 3 on the libc of 2.11BSD, identical without cache from two trees (`doc/toolchain.md`) |
| M1.5 | `m8krun` with the system calls of 2.11BSD as a second interface beside that of MUTOS (`--abi bsd`): numbers, argument passing and error return of the port, long names, variable directory entries, `stat` of PL500, `sigaction` signals, `select`, `vfork`, `wait4`, sessions of a terminal as far as `csh` needs them. The part of M2.4 that fixes the system call interface is decided first. Added on 2026-12-29. | every number of `init_sysent.c` is implemented or listed with the error it returns (script); structure layouts against the PL500 headers as compiled by our compiler | one program per call with one error case; the same programs are run on the kernel in M4 and must print the same | done 2026-12-30: `doc/syscall.md` sections 7 and 8, `doc/m8krun.md`; `ptrace` with M2.4, sockets with M7 |
| M1.6 | libc of PL500 for the Z8001, brought forward from M4.1: call stubs, `crt0`, `setjmp`, signal trampoline, C versions of the PDP-11 assembler routines | string and conversion routines against the host | `make`, `sh` and some commands under `m8krun --abi bsd` | done 2026-12-30: `doc/libc.md`; `libc_p`, `prof` and `csh` open |

- **Proof:** `ccom/TEST`, a random expression test against the host compiler, and round trips through `as` and `ld`.

### M2: design of the machine-dependent part (document only)

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M2.1 | Function by function list of `sys/pdp`: keep, rewrite, drop. | every function of `sys/pdp` appears in the list (script) | - | done 2026-12-30: `doc/design.md` |
| M2.2 | Memory map: fixed addresses of the U880 side, kernel data, u page, windows, base text, overlay area, physical layout for 1 and 4 MB. | memory map in a machine-readable file, checked for overlaps | map agrees with the emulator board | done 2026-12-30: `doc/design.md` |
| M2.3 | u area: contents, kernel stack size (2 KB on the PDP-11), stack overflow check. | size of `struct user` from the compiler | - | done 2026-12-30: `doc/design.md` |
| M2.4 | Interfaces: trap frame, system call, signal frame, `ptrace`, core file, `vfork`. | structure offsets in C and assembler agree | - | done 2026-12-30: `doc/design.md` |
| M2.5 | Interrupt levels: mapping of `spl0` to `spl7` onto the vectored interrupts of the Z8001. | table of `spl` levels complete | - | done 2026-12-30: `doc/design.md` |

- **Gate G1:** owner's review of the document. **Passed 2026-12-30.**

### M3: the kernel starts

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M3.1 | Host tool that creates, fills and checks a 2.11BSD file system (1 KB blocks, long names, big-endian). | inode, directory, indirect block and free list code; damaged images are detected | create, fill, read back, check; random file trees | done 2026-12-30: `tools/fs211.py`, `doc/filesystem.md`; images equal those of PL500's `mkfs` and pass its `fsck`; two errors of PL500 (`fsck` rejects the last inode, `dcheck` never runs its second pass) to be corrected with M5.3 |
| M3.2 | Configuration: `config` for the new machine, generated files, kernel make file with overlays. | `config` output against expected files | kernel links, table and overlay checks pass | done 2026-12-30: `./mk kernel`, `doc/kernel_build.md`; the `make` of the guest gives the same bytes; the functions of M3.3 to M3.5 are stubs that panic (`design/stubs.txt`), nothing runs yet |
| M3.3 | Start code, traps, interrupts, clock, console output, `panic` with register dump. | trap frame layout | start messages, `panic` on purpose, clock rate | done 2026-12-30: `doc/kernel_build.md`, `doc/mailbox.md`; the kernel runs in the emulator up to the first function of M3.4.  For M3.4: `savemap` (every trap of a user and every tick needs it), `choverlay`, test of signal delivery and stack growth; for M3.5: the boot program reads `/unix`; open: floating point emulation (SIGILL until then), reading the clock chip |
| M3.4 | Memory: `coremap`, page windows, `copyin`/`copyout`, `fubyte`, buffers and clists outside the data space. | `coremap` and page arithmetic on the host | copy routines at page and segment borders, bad addresses give `EFAULT` | done 2026-12-31: `doc/memory.md`; coremap in whole pages, windows, copy routines, process mapping, `resume`, swapping, a short way for `sc #255`, stack growth, signals and core.  Tested with a memory disk that exists only in the tests: `fork`, `vfork`, `exec` of five formats, pipes, signals, 20 processes on 384 KB.  Base 4.8 KB below its limit.  Open for M4.2: a process switch through a pipe takes 9.7 ms, find out where |
| M3.5 | Disk driver for the mailbox, root mount, `/etc/init` started. | block number arithmetic | read, write, read back; error injection from the emulator; `init` starts | done 2026-12-31: `doc/mailbox.md` (disks), `doc/kernel_build.md` (boot); driver `md`, boot program reads `/unix`, root on `md4a`, swap on `md4b`, raw transfers, `/dev/mem`; `init` and `sh` of PL500 run in single user mode (`tests/test_md_single.py`).  Not tried: floppy units, real hardware |

- **Proof:** in the emulator, start messages, mounted root and a tiny static `init` that prints a line and reads one back; on 1 MB and 4 MB, also with random memory at power-on.

### M4: shell

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M4.1 | libc of M1.6 on the kernel; routines in assembler where measurement asks for it. | string and conversion routines against the host | each system call once in the guest, with one error case | open |
| M4.2 | Process life cycle: `fork`, `vfork`, `exec` with all four formats, `exit`, `wait4`, `sbrk`, stack growth. | - | `fork`, `vfork`, `exec`, `wait4` in loops; memory balance returns to its start value | open |
| M4.3 | Swapping, shared text, full memory and full swap without `panic`. | swap map arithmetic | load beyond memory and beyond swap, no `panic` | open |
| M4.4 | Signals with masks and signal stack, pipes, `select`, `ptrace`. | - | signal masks, signal in an overlay, pipes, `select`, `ptrace` | open |
| M4.5 | `sh` and about 40 basic commands. | host runs of the commands under `m8krun` | scripted shell session | host part done 2026-12-31: `./mk commands`, `doc/commands.md` (`sh` and 55 programs under `m8krun`); open: the session on the kernel and the list "to be repeated on the kernel" |
| M4.6 | DiskTool support for the file system, in a5120emu. | DiskTool against the tool of M3.1, both directions | image written by the guest | open |

- **Proof:** scripted shell session, process and memory balance after load, `icheck`/`fsck` clean after every run.

### M5: multi-user system

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M5.1 | Terminal driver with several lines, `getty`, `login`, `passwd`, `termcap` entry for the A5120 screen. | - | several logins, special characters, hang-up | open |
| M5.2 | `csh` with job control, `ex`/`vi`, `more`, `Mail`, `cron`, `lpr`. | - | stop, background and continue jobs; `vi` screen contents | open |
| M5.3 | `fsck`, `dump`, `restor`, `tar`, clean shutdown and reboot. | - | `fsck` repairs prepared damage; dump and restore round trip | open |
| M5.4 | The remaining programs in groups; a list states for each: runs, runs with limits, not ported and why. | - | at least one typical call per program, compared with a reference | open |
| M5.5 | Regression set in stages, on the pattern of `kregress`, with deliberately broken kernels as counter-checks. | stage selection | broken kernels are detected | open |

- **Proof:** three logins under load for a long run, and the full regression set.

### M6: self-hosting and release

| Package | Content | Unit tests | System tests | State |
|---|---|---|---|---|
| M6.1 | Tool chain built in the guest equals the host build byte for byte. | - | byte comparison | open |
| M6.2 | Kernel built in the guest equals the host build, and the kernel it produces builds the same again. | - | byte comparison, two generations | open |
| M6.3 | Disk image, installation guide, list of differences from 2.11BSD. | - | installation from the image alone, following the guide | open |

- **Release 1.0.**

### M7: afterwards
- Networking over SLIP, without supervisor mode: concept in `doc/net_supervisor.md`; M2.2 keeps the reservations of its section 8.
- Option: Ethernet card on the Z80 bus (KCNet or NE1000/RTL8019AS), after SLIP: `doc/net_supervisor.md`, section 9.
- Real hardware, once the board is built: board test, then the regression set.
- Larger partitions than 8 MB.

## 6. Order and dependencies

- M0 comes first and alone. After G0, M1 and M2 can run side by side.
- M3.1 needs nothing from M1 and can be brought forward.
- M4.6 and larger partitions need work in a5120emu; they do not block M4.
- Changes that MUTOS-plus makes to `c1`, `as` or `ld` are looked through at the start of M1 and again before M6, not continuously.

## 7. Tests

**Rule:** no change without a test that fails without it.  Each package plans its unit and system tests before the code is written (columns in
section 5) and lists the results when it is finished.

### 7.1 Kinds of tests

| Kind | What | Where |
|---|---|---|
| Unit | compiler passes, object format, file system tool, tables, overlay checks, arithmetic helpers | host, `tests/`, pytest |
| System, host | whole tool chain, libc and commands under `m8krun`; with the 2.11BSD interface of M1.5; the seed tools of MUTOS keep running with the old one | host |
| System, guest | start, process, memory, signal, terminal and disk tests in the emulator, always on copies of the disk images | emulator, marker `guest` |
| Counter-check | each important test is shown to fail with a deliberately wrong compiler, kernel or program | with the test |
| Measurement | kernel text, data and reserve, start time, `fork`, `exec`, context switch, disk rate; kept from M3 on | `doc/` |

Skipped tests do not count as passed; their number and reason are reported.  Expected values are never adjusted to a wrong result.

### 7.2 Regression test before every merge

Each package is developed on its own branch.  It is merged into `main` only after the regression set has passed **on the state that will be
merged**, that is with the current `main` already merged in.

| Stage | Contents | When |
|---|---|---|
| R0 | all host unit tests; imported originals untouched except for listed files | every commit |
| R1 | R0, all host system tests, compile run over `sys/sys` with sizes compared to the last merged state | before every merge |
| R2 (from M3) | R1, kernel build, start, process, memory and disk tests on 1 MB and 4 MB | before every merge that touches kernel, libc or tool chain |
| R3 (from M5) | R2, long load run, counter-checks with broken kernels, guest build compared with the host build | before a milestone or release |

`./mk regress` runs the highest stage that exists and writes a summary.  A red or skipped test blocks the merge unless its cause is known, written
down and unrelated to the package.  A fault found later first gets a test, then its fix.

## 8. Risks and answers

- **Kernel data does not fit.** Most serious; tested first (G0). Answers: smaller tables, more tables behind windows.
- **Kernel text.** At patch level 431, 60 files of `sys/sys` gave 92.8 KB with another Z8000 compiler, no optimizer, no drivers (*measured*). Overlays are certain; the open question is how often they switch. A program overlay switch costs about 180 µs in MUTOS-plus at 4 MHz (*measured*).
- **`c1` errors.** Unsigned long and byte types are new ground. Answer: random tests against the host compiler before any kernel work.
- **Stack growth.** An instruction may touch memory far below the stack pointer. Answer: warning zone as in MUTOS-plus, compiler checks large frames on entry if needed.
- **Speed.** Not known at 4 to 8 MHz; measured from M3 on, disk and overlay switches first.
- **Disk space.** Four drives of 8 MB hold the system, hardly all sources (*assumed*). Answer: sources on the host until partitions grow.
- **PL500 is new.** Corrections are likely; they go to `211bsd` first and are merged.
- **Licences.** Files with restrictive notices stay out; each program is looked at when it is ported.

## 9. How the work is done

* **Agents:** packages with a clear task and a testable result (implementation plus tests) go to Sonnet 5.6 agents where that is sensible.  The main
  session cuts the packages, writes the task, reviews the changes, repeats the acceptance tests itself, writes the documentation, commits and merges.
* **Not delegated:** design decisions (M2, gates G0 and G1), interfaces between packages, and anything smaller than the task description would be.
* **Rules for agents:** own git worktree and branch; the files of the package are named; no commit, push, stash or documentation changes; long runs in
  the background with a time limit; the report gives commands, results, counter-checks, deviations and open points.
* **Parallel work** only on separate files.
* **After each package:** state and results in section 5 and in the document of the package, regression test, merge with `--no-ff`.
* **Pushing to GitHub** only when the owner asks for it.

## 10. Owner's decisions

The plan was approved without answers to the questions below.  Work proceeds on the proposals; each can still be changed.

| Question | Assumed until decided otherwise | Needed by |
|---|---|---|
| File system on disk big-endian, not readable by a PDP-11 | yes | M3.1 |
| Memory | 1 MB and 4 MB both supported, 4 MB recommended | M2.2 |
| Version names | 0.1 at M3, 1.0 at M6 | M3 |
| Push to GitHub | not before the owner asks | - |
