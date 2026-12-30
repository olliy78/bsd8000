# m8krun: Z8001 user programs on the host

`tools/m8krun/` runs a program of the Z8001 on Linux: the Z8000 core of the emulator project executes it, `m8krun` performs its system calls.
`python3 tools/m8krun/m8krun.py` builds it and prints its path; `m8krun --help` lists the options.

```
m8krun [--abi mutos|bsd] -m /w=DIRECTORY [-m GUEST=HOST ...] [--trace[=FILE]] -- PROGRAM ARGUMENTS
```

## The two interfaces

* `--abi mutos` (default): MUTOS 8000, as the seed tools need it.  Formats `E707`, `E807`, `E810`, `E811`, `E830`, `E831`.
* `--abi bsd`: 2.11BSD as in `syscall.md`.  Formats `E807`, `E810`, `E811`, `E830`, `E831` with the header of PL500;
  `sc #255` switches the overlay.  The calls and every difference from
  PL500 are in `syscall.md`, sections 7 and 8; `--bsd-calls` prints the table.

The interface is chosen for the whole tree of processes.

A running program with shared text cannot be written (`ETXTBSY`).  `m8krun` knows it by device and inode number of the host and therefore keeps
the file open: else the host may give the number of a removed or replaced program to a new file.  Until 2026-12-30 that made `cpp` and `ld`
fail now and then with "cannot create temp" while a parallel test replaced them.

## Confinement

A guest sees the mounted directories (`-m`, `--root`), an own `/tmp`, `/dev/console`, `/dev/tty` and `/dev/null`.  Names are resolved by `m8krun`
component by component; no `..` and no symbolic link leads out.  A directory of the root (`-r`) stays visible when only something below it is
mounted: the private `/usr/tmp` does not hide `ROOT/usr` (`test_bsd_files.py`; with `--abi bsd` it did until 2026-12-30).  Calls that would change the host system (mount, reboot, setting the clock,
device nodes, owners) either fail or act on tables of `m8krun` only.  It is not a sandbox against a program that exploits an error of `m8krun`.

The guest processes are processes of the host.  `SIGHUP`, `SIGINT`, `SIGQUIT`, `SIGTERM` to `m8krun` go to them, and who stays is killed
after two seconds; with `--abi bsd` on a terminal, `SIGINT`, `SIGQUIT` and `SIGTSTP` go to the foreground process group of the terminal and
nobody is killed.  `SIGKILL` of the first process of `m8krun` cannot be passed on.

## Sources

| File | Contents |
|---|---|
| `main.cpp`, `cpu.cpp`, `mem.cpp`, `exec.cpp`, `fs.cpp`, `tty.cpp`, `fp.cpp` | common part |
| `sys.cpp` | the MUTOS calls |
| `bsd_sys.cpp` | table of the BSD calls, entry and return, ids, time, limits, sysctl |
| `bsd_fs.cpp` | name lookup, files, directories, `stat`, `select` |
| `bsd_proc.cpp`, `bsd_sig.cpp` | processes, `execve`; signals |
| `bsd_tty.cpp` | `ioctl`, the terminal |

## Tests

`tests/test_bsd_*.py` build the programs of `tests/data/bsd/` with our own tool chain against the headers of this tree.  There is no BSD libc
yet (M1.6), so `tests/bsdutil.py` generates the call stubs from `init_sysent.c` and a start file.  `BSD8000_M8KRUN_BSD=PATH` runs the programs
with another `m8krun` (counter-checks) without invalidating the tool cache.
