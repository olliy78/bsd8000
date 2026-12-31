# Commands (plan M4.5, host part)

`./mk commands` builds `sh` and the basic commands of 2.11BSD PL500 for the Z8001 with the stage 2 tool chain
(`tools/cmdbuild.py`) and installs them into `work/commands/root` with the paths, modes and hard links of the PL500 make
files; `work/commands/sizes.txt` lists the sizes.  `./mk commands --image FILE [--blocks N]` also writes a root file system
(`tools/fs211.py`).  Compiler and loader options come from each Makefile (`CFLAGS`, `LDFLAGS`; `ps` has `cc -i` in the
command line).  Programs are installed without symbols (`install -s`).

All 56 programs are built; none needs overlays, all use separate I and D space (magic 0xE811).  "runs" means: under
`m8krun --abi bsd` on the host.  On the kernel `init`, `sh`, `echo`, `ls`, `cat`, `cp`, `cmp`, `rm` and `sync` have run from a disk in single user mode
(`tests/test_md_single.py`, M3.5); the other programs have not.  Device nodes of `md` exist for units 0 and 4.  Tests: `tests/test_commands_<name>.py` (marked
`system`), where <name> is the last column; `test_commands_build.py` builds everything and checks the image,
`test_commands_counter.py` shows that three deliberate source errors are found.

| program | path | source | state | text / data / BSS | overlay | tests |
|---|---|---|---|---|---|---|
| cat | /bin/cat | usr/src/bin/cat.c | runs | 6998 / 520 / 110 | no | text |
| chgrp | /bin/chgrp | usr/src/bin/chgrp.c | runs (groups kept by m8krun only) | 12824 / 1374 / 1170 | no | files |
| chmod | /bin/chmod | usr/src/bin/chmod.c | runs | 6092 / 540 / 96 | no | files |
| cmp | /bin/cmp | usr/src/bin/cmp.c | runs | 6896 / 870 / 2146 | no | text |
| cp | /bin/cp | usr/src/bin/cp.c | runs | 6740 / 656 / 90 | no | files |
| date | /bin/date | usr/src/bin/date.c | runs; GMT without zone files | 16224 / 2270 / 2400 | no | system |
| dd | /bin/dd | usr/src/bin/dd.c | runs | 12446 / 1752 / 778 | no | files |
| df | /bin/df | usr/src/bin/df.c | runs; figures come from m8krun's statfs | 11890 / 792 / 1746 | no | files |
| du | /bin/du | usr/src/bin/du.c | runs | 6184 / 480 / 6138 | no | files |
| echo | /bin/echo | usr/src/bin/echo.c | runs | 3204 / 248 / 20 | no | text |
| ed | /bin/ed | usr/src/bin/ed.c | runs; temporary file limit (154 KB gives ?TMP) | 10300 / 408 / 2824 | no | text |
| expr | /bin/expr | usr/src/bin/expr.y | runs | 8524 / 1740 / 766 | no | text |
| grep | /bin/grep | usr/src/bin/grep.c | runs | 8420 / 862 / 1686 | no | text |
| kill | /bin/kill | usr/src/bin/kill.c | runs | 4834 / 1016 / 84 | no | system |
| ln | /bin/ln | usr/src/bin/ln.c | runs | 5032 / 496 / 1164 | no | files |
| mv | /bin/mv | usr/src/bin/mv.c | runs | 8012 / 836 / 194 | no | files |
| od | /bin/od | usr/src/bin/od.c | runs; words big-endian; exit status undefined (PL500) | 15246 / 1372 / 3892 | no | text |
| pwd | /bin/pwd | usr/src/bin/pwd.c | runs | 4700 / 482 / 22 | no | system |
| rm | /bin/rm | usr/src/bin/rm.c | runs | 8006 / 888 / 104 | no | files |
| rmdir | /bin/rmdir | usr/src/bin/rmdir.c | runs | 5504 / 420 / 84 | no | files |
| sync | /bin/sync | usr/src/bin/sync.c | runs; kernel effect untested | 208 / 2 / 4 | no | system (no error case: arguments are ignored) |
| tee | /bin/tee | usr/src/bin/tee.c | runs | 1274 / 66 / 16394 | no | text |
| who | /bin/who | usr/src/bin/who.c | runs on a utmp file | 14098 / 1162 / 2558 | no | system |
| ls | /bin/ls | usr/src/bin/ls/(2 files) | runs; out of memory near 700 long names | 21260 / 1696 / 7922 | no | files |
| sh | /bin/sh | usr/src/bin/sh/(20 files) | runs; no functions; see below | 18860 / 1902 / 452 | no | sh, session |
| mkdir | /bin/mkdir | usr/src/bin/mkdir/mkdir.c | runs | 9122 / 824 / 90 | no | files |
| touch | /usr/bin/touch | usr/src/usr.bin/touch/touch.c | runs | 11166 / 1250 / 2130 | no | files |
| sed | /bin/sed | usr/src/bin/sed/(2 files) | runs | 15558 / 1426 / 28674 | no | text |
| test | /bin/test | usr/src/bin/test/(2 files) | runs (also `[`) | 8350 / 1092 / 84 | no | system, sh |
| stty | /bin/stty | usr/src/bin/stty/stty.c | runs on a pseudo terminal | 10626 / 2180 / 126 | no | system |
| ps | /bin/ps | usr/src/bin/ps/ps.c | built only: reads /dev/kmem and kernel symbols | 21056 / 2052 / 2270 | no | system (error message) |
| diff | /bin/diff | usr/src/bin/diff/(3 files) | runs; 64 KB limit, `diff -h` for large files | 23192 / 2736 / 4396 | no | text |
| diffh | /usr/libexec/diffh | usr/src/bin/diff/diffh.c | runs, as `diff -h` | 6766 / 826 / 158 | no | text |
| make | /bin/make | usr/src/bin/make/(7 files) | runs | 20512 / 4188 / 9394 | no | system, session |
| basename | /usr/bin/basename | usr/src/usr.bin/basename.c | runs | 3130 / 250 / 20 | no | text |
| sleep | /usr/bin/sleep | usr/src/usr.bin/sleep.c | runs | 3970 / 372 / 20 | no | system |
| sort | /usr/bin/sort | usr/src/usr.bin/sort.c | runs | 11942 / 1946 / 1122 | no | text |
| tr | /usr/bin/tr | usr/src/usr.bin/tr.c | runs | 3462 / 258 / 800 | no | text |
| tty | /usr/bin/tty | usr/src/usr.bin/tty.c | runs | 4380 / 370 / 52 | no | system |
| uniq | /usr/bin/uniq | usr/src/usr.bin/uniq.c | runs; -c counts in 16 bits (PL500) | 6808 / 648 / 2030 | no | text |
| egrep | /usr/bin/egrep | usr/src/usr.bin/egrep.y | runs | 9994 / 1450 / 30392 | no | text |
| find | /usr/bin/find | usr/src/usr.bin/find/find.c | runs | 24064 / 2268 / 10386 | no | files |
| id | /usr/bin/id | usr/src/usr.bin/id/id.c | runs | 15480 / 1552 / 1130 | no | files |
| head | /usr/ucb/head | usr/src/ucb/head.c | runs | 6014 / 438 / 88 | no | text |
| tail | /usr/ucb/tail | usr/src/ucb/tail.c | runs | 6114 / 700 / 16526 | no | text |
| wc | /usr/ucb/wc | usr/src/ucb/wc.c | runs; exit 0 for a missing file (PL500) | 5698 / 454 / 116 | no | text |
| more | /usr/ucb/more | usr/src/ucb/more/more.c | runs; also `page` | 22538 / 1970 / 2334 | no | system |
| init | /etc/init | usr/src/sbin/init/init.c | needs the kernel (process 1) | 17282 / 1808 / 2606 | no | system (refusal) |
| mount | /sbin/mount | usr/src/sbin/mount/(3 files) | limits: lists and refuses only | 12912 / 2488 / 378 | no | system |
| umount | /sbin/umount | usr/src/sbin/umount/umount.c | limits: refuses only | 10296 / 936 / 382 | no | system |
| mkfs | /sbin/mkfs | usr/src/sbin/mkfs/mkfs.c | runs on an image file | 8398 / 1166 / 3248 | no | system (checked with tools/fs211.py) |
| mknod | /sbin/mknod | usr/src/sbin/mknod/mknod.c | needs the kernel | 4572 / 452 / 84 | no | system (usage and refusal) |
| fsck | /sbin/fsck | usr/src/sbin/fsck/(11 files) | runs on an image file (-n, -y) | 35216 / 5122 / 11334 | no | system (damaged image) |
| reboot | /sbin/reboot | usr/src/sbin/reboot/reboot.c | needs the kernel; also `halt`, `fastboot` | 18038 / 1786 / 2540 | no | system (refusal) |
| chown | /usr/sbin/chown | usr/src/usr.sbin/chown/chown.c | runs (owners kept by m8krun only) | 12644 / 1280 / 1166 | no | files |
| update | /usr/sbin/update | usr/src/usr.sbin/update/update.c | needs the kernel | 1520 / 98 / 72 | no | system (stays alive) |

Installed as shell scripts: `/bin/true`, `/bin/false`, `/usr/bin/whoami`, `/usr/bin/groups`.
Not built in this package: everything else of `usr/src` (editors `vi`/`ex`, network, accounting, `login`, `getty`,
`passwd`, `tar`, `awk`, ...).  They were not tried.

## The image

* `/dev`: table `DEVICES` in `tools/cmdbuild.py` (majors of `usr/src/sys/z8001/conf.c`).  The disk nodes are `md0a`-`md0h` and `md4a`-`md4h` with their
  raw ones (minor = unit * 8 + partition, `mailbox.md`, "Disks"); `fstab` names the root `md4a`.
* `/etc/rc` is a minimal single-user script of its own; `/etc/autoconfig` is a stub (`exit 0`); `passwd` is derived from
  `usr/src/etc/master.passwd`; `group`, `shells`, `master.passwd` are those files; `ttys` has the console only.
* `/etc/syserrlst` is the one of the tool chain's stage 2.

## Port corrections

| file | correction |
|---|---|
| `usr/src/bin/sh/`: `stak.c`, `stak.h`, `blok.c`, `brkincr.h`, `io.c`, `name.c`, `service.c`, `word.c` | `sh` grows its memory before it uses it.  PL500 catches SIGSEGV and lets the instruction run again, which the Z8001 cannot (plan 3.3).  Without the fix long strings and argument lists were silently lost.  The break stays `BRKRSRV` (6 KB) above each new item; items without a limit (words, here documents, command substitution, `read`) are checked while they grow. |
| `usr/src/ucb/more/more.c` | the a.out magic number is read big-endian and the Z8001 magic numbers are refused as "Not a text file" |
| `usr/src/lib/ccom/c12.c` | tool chain: see below |

## Faults outside the commands

* `c1` folded constant `unsigned long` `/`, `%%` and `>>` wrongly or not at all (`stty` failed with "Illegal
  initialization").  Corrected in `c12.c`; smallest case `int m = (int)(0x80000000>>16);`, test `tests/test_c1_ulfold.py`.
* Open: the userland `<machine/...>` still is the PDP-11 one (`usr/include/machine -> ./pdp`, so `ENDIAN` is wrong there).
  Repointing it to `z8001` alone breaks the libc build (`netinet/in.h`: `ntohl` is a macro there and also declared).  A
  likely correction, not verified: the link to `./z8001`, a link `usr/include/z8001 -> ../../sys/z8001`, and `#ifndef ntohl`
  around the two declarations in `usr/src/sys/netinet/in.h`.  None of the commands above was seen to depend on it.

## Behaviour of PL500 left as it is

Independent of the port; the tests expect this behaviour.

* `sh`: no functions; `exit` in an interactive shell returns to the prompt; `-e` also ends on a failing condition of
  `||`; built-in commands cannot be redirected (`read a <f`); a quoted command name keeps its quote bit (`'test'`).
* `od.c` ends without `exit()`: the status is undefined.
* `test.c` and `rm.c` print "Undefined error: 0" or a second message after their own.
* `cat`, `wc`: bare `perror(name)`; `wc`, `ls`, `df` exit 0 for a missing name.
* `rm` sets `-f` when standard input is not a terminal.
* `grep` accepts an unclosed `\(`; `tr -s` squeezes only characters of the second string; `uniq -c` counts in 16 bits.
* `diff -h` writes `2,$c2,$` for a change that reaches the end of the file.
* `expr 7 / 0` prints 7 (as the PDP-11 division does).
* `sleep`, `mknod` and `stty` exit 0 after some error messages.
* `ed` has no default for `,p`.

## To be repeated on the kernel

m8krun stands in for the kernel; these need the real one.

* Owners, groups and permissions as seen by other users; set-id programs (`df`, `ps`).
* `mknod` and the device nodes; `mount`, `umount`; `df` (statfs figures).
* `init`, `/etc/rc`, `/etc/autoconfig`; `reboot`, `halt`, `fastboot`; `sync` and `update` (data on disk).
* `ps` (kernel memory and symbols), `who` with the utmp written by the system.
* `tty`, `stty`, `more` on the real console; signals and `kill` between processes; background jobs.
* The memory growth of `sh` (m8krun hands out zeroed memory on `brk`; the kernel must do the same).
* `mkfs` and `fsck` on a real device.
