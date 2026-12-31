"""The system commands of plan M4.5 (doc/commands.md) as far as m8krun can show them: test, [, date, sleep, sync, kill,
who, tty, stty, more, ps, mount, umount, mkfs, fsck, mknod, reboot, init, update, make, pwd.  What only a kernel does is listed
in doc/commands.md, "to be repeated on the kernel"."""
import datetime
import os
import struct
import subprocess
import sys
import time

import pytest

import bsdutil
import cmdutil
import fs211
import tc

pytestmark = pytest.mark.system

NAMES = ["cat", "cp", "date", "echo", "fsck", "init", "kill", "make", "mkfs", "mknod", "more", "mount", "ps", "pwd", "reboot",
         "sh", "sleep", "stty", "sync", "test", "tty", "umount", "update", "who", "wc"]


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    return cmdutil.System(tmp_path_factory.mktemp("sys"), NAMES)


def check(system, tmp_path, argv, status, out=None, err="", **kw):
    return cmdutil.case(system, tmp_path, argv, status, out, err, **kw)


TESTS = [   # arguments of test, exit status
    (["-f", "t"], 0), (["-d", "t"], 1), (["-d", "d"], 0), (["-r", "t"], 0), (["-s", "empty"], 1), (["-s", "t"], 0),
    (["-e", "nothing"], 1), (["-z", ""], 0), (["-n", ""], 1), (["abc", "=", "abc"], 0), (["abc", "!=", "abc"], 1),
    (["5", "-gt", "-7", "-a", "abc", "=", "abc"], 0), (["5", "-lt", "-7", "-o", "!", "-f", "t"], 1),
    (["100000", "-lt", "99999"], 1), (["100000", "-eq", "100000"], 0), (["(", "-f", "t", ")"], 0),
    (["-f", "a_name_with_more_than_fourteen_characters"], 0), ([], 1), (["x"], 0),
]


@pytest.mark.parametrize("args, status", TESTS, ids=[" ".join(a) or "none" for a, _ in TESTS])
def test_test(system, tmp_path, args, status):
    cmdutil.files(tmp_path, {"t": "x\n", "empty": "", "d/x": "", "a_name_with_more_than_fourteen_characters": "",
                             })
    check(system, tmp_path, ["/bin/test"] + args, status, "")
    check(system, tmp_path, ["/bin/["] + args + ["]"], status, "")


def test_test_errors(system, tmp_path):
    check(system, tmp_path, ["/bin/[", "-f", "t"], 2, "", "[: missing ]")
    # test.c calls err(), which adds the text of errno (0) to its own message
    check(system, tmp_path, ["/bin/test", "1", "="], 2, "", "test: syntax error")
    check(system, tmp_path, ["/bin/test", "a", "-eq", "1"], 2, "", "test:")


def test_date(system, tmp_path):
    """without time zone files the time is GMT"""
    out = check(system, tmp_path, ["date"], 0).out
    now = datetime.datetime.now(datetime.timezone.utc)
    got = datetime.datetime.strptime(out.strip(), "%a %b %d %H:%M:%S GMT %Y").replace(tzinfo=datetime.timezone.utc)
    assert abs((now - got).total_seconds()) < 60, out
    got = system.run(tmp_path, ["date"], options=["--time", "1000000000"])
    assert got.out == "Sun Sep  9 01:46:40 GMT 2001\n", got
    got = system.run(tmp_path, ["date"], options=["--time", "951782400"])
    assert got.out == "Tue Feb 29 00:00:00 GMT 2000\n", got
    got = system.run(tmp_path, ["date", "-u"], options=["--time", "0"])
    assert got.out == "Thu Jan  1 00:00:00 GMT 1970\n", got
    check(system, tmp_path, ["date", "x"], 1, None, "usage: date")


def test_sleep(system, tmp_path):
    start = time.monotonic()
    check(system, tmp_path, ["sleep", "2"], 0, "")
    assert time.monotonic() - start >= 1.9
    check(system, tmp_path, ["sleep", "0"], 0, "")
    check(system, tmp_path, ["sleep"], 0, "arg count\n")            # sleep.c exits 0 after its messages
    check(system, tmp_path, ["sleep", "1x"], 0, "bad character\n")


def test_sync(system, tmp_path):
    for args in ([], ["x"], ["a", "b"]):
        check(system, tmp_path, ["sync"] + args, 0, "")


def test_pwd(system, tmp_path):
    name = "a_directory_with_a_long_name/b/c"
    (tmp_path / name).mkdir(parents=True)
    check(system, tmp_path, ["pwd"], 0, "/w\n")
    got = system.sh(tmp_path, "cd %s; pwd; cd ..; pwd; cd /; pwd; cd /usr/bin; /bin/pwd\n" % name)
    assert got.out == "/w/%s\n/w/%s\n/\n/usr/bin\n" % (name, os.path.dirname(name)), got
    got = system.sh(tmp_path, "mkdir_is_not_needed=; cd nothing; echo st $?; pwd\n")
    assert "nothing: bad directory" in got.err + got.out, got


def test_kill(system, tmp_path):
    out = check(system, tmp_path, ["kill", "-l"], 0).out.split()
    assert out[:3] == ["HUP", "INT", "QUIT"] and "TERM" in out and len(out) == 30, out
    got = system.sh(tmp_path, "sleep 30 & kill $!; wait; echo done\n", timeout=20)
    assert got.out == "done\n", got
    got = system.sh(tmp_path, "sleep 30 & kill -9 $!; wait; echo done; sleep 30 & kill -TERM $!; wait; echo too\n", timeout=20)
    assert got.out == "done\ntoo\n", got
    check(system, tmp_path, ["kill"], 2, "usage: kill [ -sig ] pid ...\nfor a list of signals: kill -l\n")
    check(system, tmp_path, ["kill", "-NOSUCH", "1"], 1, "kill: NOSUCH: unknown signal; kill -l lists signals\n")
    check(system, tmp_path, ["kill", "31000"], 1, "31000: No such process\n")


def utmp(line, name, host, when):
    """one record of <utmp.h>, big-endian, the long at an even offset"""
    return struct.pack(">8s15s16sxl", line.encode(), name.encode(), host.encode(), when)


def test_who(system, tmp_path):
    cmdutil.files(tmp_path, {"u": utmp("console", "root", "", 1000000000) + utmp("tty01", "", "", 0) +
                                  utmp("tty02", "operator", "somewhere", 951782400)})
    console = "root            console Sep  9 01:46\n"
    remote = "operator        tty02   Feb 29 00:00\t(somewhere)\n"
    check(system, tmp_path, ["who", "u"], 0, console + "                tty01   Jan  1 00:00\n" + remote)
    check(system, tmp_path, ["who"], 0, "")                         # the empty utmp of the image
    got = system.run(tmp_path, ["who", "am", "i"])
    assert got.status == 0 and got.out.startswith("root ") and "tty??" in got.out, got
    check(system, tmp_path, ["who", "nothing"], 1, "", "who: cannot open nothing")


def test_tty(system, tmp_path):
    check(system, tmp_path, ["tty"], 1, "not a tty\n")
    check(system, tmp_path, ["tty", "-s"], 1, "")
    status, out = bsdutil.terminal(system.root + "/usr/bin/tty", tmp_path, [])
    assert status == 0 and out.startswith(b"/dev/"), (status, out)


def test_stty(system, tmp_path):
    status, out = bsdutil.terminal(system.root + "/bin/sh", tmp_path,
                                   [(b"# ", b"stty\n"), (b"# ", b"stty -echo; stty -a; stty echo; echo mark\n"),
                                    (b"mark\n", b"stty frob; echo st $?\n"), (b"st 0", b"\004")],
                                   options=["-r", system.root], timeout=30)
    text = out.decode("latin-1")
    assert status == 0 and "speed" in text and "rows" in text and "-echo " in text, text
    assert "unknown mode: frob" in text, text                       # stty.c exits 0 after it


def test_more(system, tmp_path):
    lines = "".join("line %d\n" % i for i in range(1, 61))
    cmdutil.files(tmp_path, {"f": lines, "bin": b"\xe8\x11" + b"\0" * 40, "a": "one\n"})
    got = system.run(tmp_path, ["more", "a", "f"])                  # not on a terminal: a copy with headings
    assert got.out == "::::::::::::::\na\n::::::::::::::\none\n::::::::::::::\nf\n::::::::::::::\n" + lines, got
    got = system.sh(tmp_path, "cat f | more\n")
    assert got.out == lines, got
    for name in ("bin", "/bin/echo", "/bin/sh"):                    # the magic numbers of the Z8001, big-endian
        got = system.run(tmp_path, ["more", name])
        assert "%s: Not a text file" % name in got.out, got
    got = system.run(tmp_path, ["more", "nothing"])
    assert "nothing: No such file or directory" in got.out + got.err, got
    status, out = bsdutil.terminal(system.root + "/bin/sh", tmp_path,
                                   [(b"# ", b"/usr/ucb/more f; echo done $?\n"), (b"--More--", b"q"), (b"done 0", b"\004")],
                                   options=["-r", system.root], timeout=30)
    assert status == 0 and b"line 1\n" in out and b"line 60\n" not in out, (status, out)


def test_ps_needs_the_kernel(system, tmp_path):
    """ps reads the memory of the kernel: here only its error is seen"""
    for args in ([], ["-ax"], ["-l"]):
        got = system.run(tmp_path, ["ps"] + args)
        assert got.status == 1 and "/dev/kmem: No such file or directory" in got.err, got


def test_mount(system, tmp_path):
    check(system, tmp_path, ["mount"], 0, "m8krun on /\n")
    check(system, tmp_path, ["umount", "-a"], 0, "")
    got = system.run(tmp_path, ["mount", "/dev/md0b", "/mnt"])
    assert got.status != 0 and got.err, got
    got = system.run(tmp_path, ["umount", "/mnt"])
    assert got.status != 0 and got.err, got
    got = system.run(tmp_path, ["mount", "-z"])
    assert got.status != 0 and "usage: mount" in got.err, got


@pytest.mark.parametrize("blocks", [50, 500, 4000])
def test_mkfs_and_fsck(system, tmp_path, blocks):
    """the file system of the guest's mkfs is read by tools/fs211.py, and its fsck agrees with both"""
    check(system, tmp_path, ["sh", "-c", ">img"], 0, "")
    got = system.run(tmp_path, ["mkfs", "-s", str(blocks), "img"])
    assert got.status == 0 and "isize = " in got.out, got
    image = str(tmp_path / "img")
    fs = fs211.FileSystem.open(image)
    assert fs.check() == [], fs.check()
    assert fs.listdir("/") == ["lost+found"]
    fs.close()
    got = system.run(tmp_path, ["fsck", "-y", "img"])
    assert got.status == 0, got


def test_fsck_repairs(system, tmp_path):
    image = str(tmp_path / "img")
    fs = fs211.FileSystem.mkfs(image, 500)
    fs.mkdir("/d")
    fs.create("/d/a_file_with_a_long_name", bytes(range(256)) * 300)       # 75 KB: indirect blocks
    fs.create("/d/b", b"y")
    ip = fs.iget(fs.namei("/d/b"))
    ip.nlink = 5
    fs.iput(ip)
    fs.set_clean(False)
    assert fs.check() != []
    fs.close()
    got = system.run(tmp_path, ["fsck", "-y", "img"])
    assert got.status == 0 and "COUNT 5 SHOULD BE 1" in got.out and "FILE SYSTEM WAS MODIFIED" in got.out, got
    fs = fs211.FileSystem.open(image)
    assert fs.check() == [] and fs.read("/d/a_file_with_a_long_name") == bytes(range(256)) * 300
    fs.close()
    got = system.run(tmp_path, ["fsck", "-n", "img"], stdin="")
    assert got.status == 0, got
    got = system.run(tmp_path, ["fsck", "nothing"])
    assert "Can't stat nothing" in got.out, got


def test_mkfs_errors(system, tmp_path):
    check(system, tmp_path, ["mkfs"], 1, "usage: [-s size] [-i bytes/ino] [-n num] [-m num] special\n")
    check(system, tmp_path, ["mkfs", "-s", "500", "/nonexistent/img"], 1, err="mkfs: cannot create /nonexistent/img")
    cmdutil.files(tmp_path, {"img": ""})
    got = system.run(tmp_path, ["mkfs", "-s", "2", "img"])
    assert got.status == 1 and "bad ratio" in got.out, got


def test_mknod(system, tmp_path):
    """device nodes exist only in the kernel: m8krun refuses them"""
    usage = "usage: mknod name b/c major minor\n"
    for args, out in (([], "arg count\n" + usage), (["n", "x", "1", "2"], usage), (["n", "c", "one", "2"], usage)):
        got = system.run(tmp_path, ["mknod"] + args)
        assert got.out == out, got                                  # mknod.c sets no exit status here
    got = system.run(tmp_path, ["mknod", "n", "c", "1", "2"])
    assert "Operation not permitted" in got.err and not (tmp_path / "n").exists(), got


def test_reboot_is_refused(system, tmp_path):
    """confined: m8krun gives no process 1 and reboots nothing"""
    check(system, tmp_path, ["/sbin/reboot", "-x"], 64, err="usage: reboot [-")
    check(system, tmp_path, ["/sbin/reboot"], 77, err="reboot: can't idle init")
    check(system, tmp_path, ["/sbin/halt"], 77, err="halt: can't idle init")
    check(system, tmp_path, ["/sbin/fastboot"], 77, err="fastboot: can't idle init")


def test_init_refuses(system, tmp_path):
    """init does its work only as process 1 (to be repeated on the kernel)"""
    check(system, tmp_path, ["/etc/init"], 1, "")
    check(system, tmp_path, ["/etc/init", "-1"], 1, "")
    check(system, tmp_path, ["/etc/init", "x"], 1, "")


def test_update_stays(system, tmp_path):
    """update returns at once and leaves a process behind that syncs every 30 seconds"""
    with pytest.raises(subprocess.TimeoutExpired):
        system.run(tmp_path, ["update"], timeout=4)


MAKEFILE = """OBJ=b
all: c d
\techo done $@
b: a
\tcp a b
c: ${OBJ}
\tcat b b >c
.SUFFIXES: .x .y
.x.y:
\tcp $< $@
d: e.y
\tcp e.y d
"""


def test_make(system, tmp_path):
    cmdutil.files(tmp_path, {"makefile": MAKEFILE, "a": "x\n", "e.x": "suffix rule\n"})
    got = check(system, tmp_path, ["make"], 0)
    assert got.out == "cp a b\ncat b b >c\ncp e.x e.y\ncp e.y d\necho done all\ndone all\n", got
    assert cmdutil.read(tmp_path, "c") == "x\nx\n" and cmdutil.read(tmp_path, "d") == "suffix rule\n"
    got = check(system, tmp_path, ["make"], 0)
    assert got.out == "echo done all\ndone all\n", got
    got = check(system, tmp_path, ["make", "-n", "c", "OBJ=a"], 0)
    assert "up to date" in got.out, got
    got = system.run(tmp_path, ["make", "nothing"])
    assert got.status == 1 and "Don't know how to make nothing" in got.out + got.err, got
    cmdutil.files(tmp_path, {"f": "x:\n\tfalse\n"})
    got = system.run(tmp_path, ["make", "-f", "f"])
    assert got.status == 1 and "*** Exit 1" in got.out, got
