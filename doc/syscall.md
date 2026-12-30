# System call and signal interface of the Z8001 port

Part of M2.4, fixed early because `m8krun` (M1.5) and libc (M1.6) need it.  Status: *decision*, open to the owner's review at G1.
Read in PL500: `sys/pdp/trap.c`, `machdep2.c`, `sys/sys/init_sysent.c`, `kern_fork.c`, `lib/libc/pdp/sys`, `gen/setjmp.s`; in mutos8k:
`mutos-plus/kernel/c/trap.c` and libc.

## 1. Principle

The interface is that of 2.11BSD on the PDP-11, not that of MUTOS.  Numbers, arguments, results and errors stay as in PL500, so that the
kernel's shared files (`struct a { ... } *uap = u.u_ap`) and libc change as little as possible.

| PDP-11 | Z8001 | Use |
|---|---|---|
| `sys n` | `sc #n` | the number is the low byte of the instruction, 1 to 155 |
| `r0` | r2 | first result word, error number |
| `r1` | r3 | second result word |
| `r5` | r14 | frame pointer |
| `sp` | r15 | stack pointer |
| carry in `ps` | C in the FCW | error |
| `emt` (overlay switch) | `sc #255` | outside the table; new number in r0, the old one returned in r0; MUTOS uses `sc #80H`, which is `rename` here |

r2 and rr2 are also the registers of `int` and `long` function results, so a stub does not move anything.

## 2. A call

```
_read:	sc	#3
	jp	c,x_error	! errno = r2; r2 = -1
	ret
```

* **Arguments** are where the C caller pushed them: the kernel copies `sy_narg` words from r15+2 (above the return address), as on the PDP-11.
  A `long` is two words, high word first, on both machines.  The stub makes no frame.
* **Result:** `u.u_r`: `r_val1` in r2, `r_val2` in r3.  A `long` result (`r_off`, `r_time`) has its high word in r2 on both machines, because
  the PDP-11 also stores the high word first.  r3 starts with the caller's value, as `r_val2` does.
* **Error:** C set, error number in r2, r3 unchanged.  Success: C clear.
* **Restart** (`ERESTART`): the PC goes back by 2, the length of `sc`.
* **Other registers** are unchanged after a call, r0 and r1 included.
* **`fork`, `vfork`:** the parent returns 2 bytes further (`kern_fork.c` adds `NBPW` to the PC): one `jr` stands there for the child.
  `vfork` keeps its return address in a register, since the child overwrites the stack.
* **Not carried over:** `fetchi` (153, reads instruction space for the PDP-11 debugger) and `fperr` (155) are decided in M2.4; until then they
  behave as an unknown number does in PL500 (`nosys`, `pdp/trap.c`): `SIGSYS` is posted, and the call returns `EINVAL` if that signal is ignored.

## 2a. Overlays

`sc #255` maps the overlay in r0 (0: none) and returns the number of the one before in r0; other registers and the flags are unchanged.  A number
the program does not have, or a program without overlays: `SIGEMT`, as for an `emt` that PL500 does not know.  The handler of a signal starts
with the overlay that was mapped; as every function of an overlay is entered through its thunk, it need not be another one.

## 3. Signals

* `sigaction` gets the address of the trampoline as an extra first argument, as in PL500.  The kernel starts the trampoline.
* The handler's address is in **r1**: r0 cannot be used as an address register on the Z8000.
* Frame at r15 on entry, as in `sendsig`: signal number, code, pointer to the context, `struct sigcontext`.

| `struct sigcontext` | Contents |
|---|---|
| `sc_onstack`, `sc_mask` | as in PL500 |
| `sc_sp`, `sc_fp` | r15, r14 |
| `sc_r[8]` | r0 to r7; PL500 has `sc_r1`, `sc_r0`.  The handler itself saves r8 to r13 |
| `sc_pc`, `sc_ps` | PC, FCW |
| `sc_ovno` | number of the overlay that was mapped; `sigreturn` maps it again, an impossible number gives `EINVAL` |

* `usr/include/signal.h` still declares PL500's `sc_r1`, `sc_r0`, which `machdep.c` of PL500 uses; the header changes together with the kernel.
  The test programs declare the structure above themselves (`tests/data/bsd/z8ctx.h`).
* `sigreturn` accepts from the user only the condition bits C, Z, S, P/V, D and H of the FCW; anything else gives `EINVAL`.
* The floating point state is not saved, as in PL500 (`sendsig` has no code for it): a handler that computes with floating point changes the
  registers of the interrupted program.  *To be looked at again with the floating point emulation.*

## 4. `setjmp`, `longjmp`

As in PL500: `jmp_buf` is a `struct sigcontext`, `longjmp` walks back the frames (`rollback`) so that register variables have their latest values,
then calls `sigreturn`.  This works only if every frame is complete when a signal arrives.  Stubs have no frame, and `csv` sets r14 with
one instruction, so no half-made frame is visible (mutos8k had errors of this kind).

## 5. Start of a program

`execve` leaves the argument block on the stack in the form PL500 `crt0` expects; registers r0 to r7 are 0, the FCW has no condition bits set.
The entry address comes from the header.

## 6. Tests

M1.5 and M1.6: argument words of each call (script against `init_sysent.c`), 1 to 6 arguments, `long` arguments and results, error and success
flag, unchanged registers, `fork`/`vfork` return points, signal during a blocking call with and without restart, `longjmp` out of a handler
with register variables, forged `sigcontext`.  M4 runs the same programs on the kernel.

## 7. The calls in `m8krun --abi bsd`

`m8krun --bsd-calls` prints every number of `init_sysent.c` with its name, its argument words and what `m8krun` does with it;
`tests/test_bsd_table.py` compares that with `init_sysent.c`.  Built without `INET`, as the table is.

Implemented (numbers):

| Group | Calls |
|---|---|
| processes | exit 1, fork 2, wait4 7, execv 11, execve 59 (with `#!`), vfork 66, brk 69, getpgrp 81, setpgrp 82 |
| files | read 3, write 4, open 5, close 6, lseek 19, saccess 33, sync 36, dup 41, pipe 42, umask 60, dup2 90, fcntl 92, select 93, fsync 95, readv 120, writev 121, flock 131, pselect 65 |
| names | link 9, unlink 10, chdir 12, fchdir 13, mknod 14, chmod 15, chown 16, chflags 17, fchflags 18, statfs 28, fstatfs 29, getfsstat 30, stat 38, lstat 40, symlink 57, readlink 58, chroot 61, fstat 62, fchown 123, fchmod 124, rename 128, truncate 129, ftruncate 130, mkdir 136, rmdir 137, utimes 138 |
| signals | sigaction 31, sigprocmask 32, sigpending 34, sigaltstack 35, kill 37, sigwait 56, sigreturn 103, sigsuspend 107, sigstack 112, killpg 146 |
| terminal | ioctl 54 |
| ids, time, system | getpid 20, __sysctl 23, getuid 24, geteuid 25, getppid 27, getlogin 39, setlogin 43, profil 44, setuid 45, seteuid 46, getgid 47, getegid 48, setgid 49, setegid 50, lock 53, vhangup 76, getgroups 79, setgroups 80, setitimer 83, getitimer 86, getdtablesize 89, setpriority 96, getpriority 100, gettimeofday 116, getrusage 117, getrlimit 144, setrlimit 145 |

Listed with an error (nothing happens on the host):

| Calls | Result |
|---|---|
| smount 21, umount 22, phys 52, reboot 55, settimeofday 122, adjtime 140, ucall 154 | `EPERM`, also for root |
| ptrace 26 | `EINVAL`; decided in M2.4 |
| socket 97, socketpair 135 (`nonet`) | `EPROTONOSUPPORT` |
| setquota 148, qquota 149 | `EINVAL`, as PL500 without `QUOTA` |
| nostk 152 | `EINVAL` |
| fetchi 153, fperr 155 and every `nosys` number (the network calls among them) | `SIGSYS`; `EINVAL` if it is ignored |

## 8. Where `m8krun` differs from PL500

The programs of `tests/data/bsd/` print the same on the kernel, except `confine.c`, `escape.c` and `refused.c`, which test what follows.

**Files.**  The files are those of the host, below the mounted directories only.

* A symbolic link is never followed by the host: its string is resolved as a path of the guest (an absolute one from the root of the process).
  On the host the link holds the guest string, so a host program that follows it goes elsewhere.
* Owner, group, set-id and sticky bits and `st_flags` are kept in a table of `m8krun`, not in the host file, and end with `m8krun`.  Files that
  existed before belong to user 0, group 1.  Inode and device numbers are invented.  `st_blocks` comes from the size.
* A name longer than 63 bytes on the host is hidden.  The entries of a directory come sorted by name, not in the order of creation.
* `link` and `unlink` of a directory give `EPERM` also for root.  `rename` and `link` across mounted directories give `EXDEV`.
* `mknod` makes plain files only; for devices `EPERM`.  The only devices are `/dev/console`, `/dev/tty`, `/dev/null`.
* A directory that a process stands in or holds open and that is then renamed is not followed: names relative to it give `ENOENT`, `fstat`
  `EBADF`.  If the name is taken by a symbolic link, this keeps the host from walking through it.
* All calls that use a name run one after the other across the processes (`bsd::NameLock`).
* `lseek` to a negative offset gives `EINVAL`.  `statfs` and `getfsstat` return invented, fixed numbers, `getfsstat` the root only.
  `sync` does nothing.  A pipe is one of the host with 4096 bytes: how full it is when a writer sleeps may differ.
* `open` of a device or FIFO of the host that lies in a mounted directory gives `ENXIO`.

**Processes and signals.**

* `vfork` is a `fork`: the child has a copy of the data space, which goes back to the waiting parent when the child calls `execve` or ends.
  The mapped overlay belongs to the process, not to the data space: the parent keeps its own.
  Descriptors, signal actions and ids are those of a `fork`.
* `execve` of the `0407` segmented format of MUTOS (`E707`) gives `ENOEXEC`.
* A core file is `<name>.core` with 1024 zero bytes (the u area is not laid out yet), data and stack.
* `ITIMER_REAL` counts real seconds of the host, `ITIMER_VIRTUAL` and `ITIMER_PROF` count executed instructions (50 ticks a second);
  `ITIMER_PROF` includes no system time.
* The priority of `setpriority` is kept and returned but changes nothing.  `rlimit` is kept; only `RLIMIT_DATA` and `RLIMIT_CORE` act.
* The first process has parent 1: its process group is orphaned, so the stop signals of the terminal do not stop it.

**Terminal and system.**

* There is one terminal, the one `m8krun` was started on.  `sgttyb`, `tchars`, `ltchars` and the local modes are translated to `termios` of the
  host; delays, parity, speeds, `werase`, `rprnt`, `lnext` and the line disciplines have no effect of their own.  `TIOCSTI` gives `EPERM`.
  `TIOCSWINSZ` changes only what the guest sees.  `FIOASYNC` does nothing: there is no `SIGIO`.
* The time zone is UTC; `--time` fixes the clock.  `__sysctl` knows the `kern` and `hw` values that are single numbers or strings; the process,
  file, inode and text tables give `EOPNOTSUPP`.  `vhangup` and `lock` succeed for root and do nothing.
