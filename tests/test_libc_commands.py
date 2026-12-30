"""Commands of 2.11BSD PL500, built from their unchanged sources with the libc of the Z8001 (plan M1.6), run under
m8krun --abi bsd: typical calls with their output, and shell scripts with pipes, redirection, background processes and
loops."""
import os
import subprocess

import pytest

import libccmd
import libcutil

pytestmark = pytest.mark.system

PASSWD = "root:*:0:1:System:/:/bin/sh\ntester:*:100:20:Tester:/w:/bin/sh\n"
GROUP = "wheel:*:0:root\nstaff:*:20:tester\n"


@pytest.fixture(scope="module")
def cmds(tmp_path_factory):
    return libccmd.Commands(tmp_path_factory.mktemp("cmds"))


@pytest.fixture(scope="module")
def etc(tmp_path_factory):
    d = tmp_path_factory.mktemp("etc")
    (d / "passwd").write_text(PASSWD)
    (d / "group").write_text(GROUP)
    return str(d)


def work(tmp_path, files):
    for name, data in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data, encoding="latin-1")
    return tmp_path


def call(cmds, name, cwd, *args, mounts=None, **kw):
    return libcutil.run(cmds.build(name), cwd, list(args), mounts=mounts, **kw)


NUMBERS = "10\n9\n-3\n100\n0\n25\n9\n"
TEXT = "the quick brown fox\njumps over\nthe lazy dog\nThe end\n"


@pytest.mark.parametrize("name, args, status, out", [
    ("echo", ["a", "b  c", "-n"], 0, "a b  c -n\n"),
    ("echo", ["-n", "x"], 0, "x"),
    ("cat", ["t", "n"], 0, TEXT + NUMBERS),
    ("cat", ["-n", "t"], 0, "".join("     %d\t%s\n" % (k + 1, s) for k, s in enumerate(TEXT.splitlines()))),
    ("wc", ["t"], 0, "       4      11      52 t\n"),
    ("wc", ["-l", "t", "n"], 0, "       4 t\n       7 n\n      11 total\n"),
    ("grep", ["-n", "the", "t"], 0, "1:the quick brown fox\n3:the lazy dog\n"),
    ("grep", ["-c", "-i", "^the", "t"], 0, "3\n"),
    ("grep", ["nothing", "t"], 1, ""),
    ("egrep", ["(fox|dog)$", "t"], 0, "the quick brown fox\nthe lazy dog\n"),
    ("egrep", ["-v", "q+u|j[a-z]+s", "t"], 0, "the lazy dog\nThe end\n"),
    ("sort", ["-n", "n"], 0, "-3\n0\n9\n9\n10\n25\n100\n"),
    ("sort", ["-u", "-r", "n"], 0, "9\n25\n100\n10\n0\n-3\n"),
    ("sort", ["-f", "t"], 0, "jumps over\nThe end\nthe lazy dog\nthe quick brown fox\n"),
    ("sed", ["-n", "s/the \\([a-z]*\\) /\\1: /p", "t"], 0, "quick: brown fox\nlazy: dog\n"),
    ("sed", ["2,3d", "t"], 0, "the quick brown fox\nThe end\n"),
    ("sed", ["y/abc/ABC/;$!G", "n"], 0, "".join(s + "\n\n" for s in NUMBERS.split()[:-1]) + "9\n"),
    ("test", ["-f", "t"], 0, ""),
    ("test", ["-d", "t"], 1, ""),
    ("test", ["5", "-gt", "-7", "-a", "abc", "=", "abc"], 0, ""),
    ("test", ["100000", "-lt", "99999"], 1, ""),
    ("expr", ["100000", "*", "3", "+", "2"], 0, "300002\n"),
    ("expr", ["hello", ":", "h\\(.*\\)o"], 0, "ell\n"),
    ("expr", ["7", "%", "3", "=", "1"], 0, "1\n"),
    ("pwd", [], 0, "/w\n"),
])
def test_command(cmds, tmp_path, name, args, status, out):
    work(tmp_path, {"t": TEXT, "n": NUMBERS})
    got = call(cmds, name, tmp_path, *args)
    assert got == (status, out), got


def test_files(cmds, tmp_path, etc):
    work(tmp_path, {"d/one": "1\n", "d/two": "22\n" * 2000, "d/.hidden": ""})
    mounts = {"/etc": etc}
    assert call(cmds, "ls", tmp_path, "d") == (0, ".hidden\none\ntwo\n")   # the superuser gets -A
    assert call(cmds, "ls", tmp_path, "-a", "d") == (0, ".\n..\n.hidden\none\ntwo\n")
    assert call(cmds, "cp", tmp_path, "d/two", "d/three") == (0, "")
    assert (tmp_path / "d" / "three").read_bytes() == b"22\n" * 2000
    assert call(cmds, "mv", tmp_path, "d/three", "d/four") == (0, "")
    status, out = call(cmds, "ls", tmp_path, "-l", "d", mounts=mounts)
    lines = out.split("\n")
    assert status == 0 and lines[0].startswith("total ") and [s.split()[-1] for s in lines[1:-1]] == [".hidden", "four", "one", "two"]
    assert lines[2].startswith("-rw") and " 6000 " in lines[2], out
    assert call(cmds, "rm", tmp_path, "d/four", "d/one") == (0, "")
    assert sorted(os.listdir(tmp_path / "d")) == [".hidden", "two"]


def test_date(cmds, tmp_path):
    """date prints the time of the host in GMT (no time zone files in the guest)"""
    import datetime
    status, out = call(cmds, "date", tmp_path)
    assert status == 0, (status, out)
    now = datetime.datetime.now(datetime.timezone.utc)
    got = datetime.datetime.strptime(out.strip(), "%a %b %d %H:%M:%S GMT %Y").replace(tzinfo=datetime.timezone.utc)
    assert abs((now - got).total_seconds()) < 60, out


def test_make(cmds, tmp_path):
    work(tmp_path, {"makefile": "all: b c\n\techo done $@\nb: a\n\tcp a b\nc: b\n\tcat b b >c\n", "a": "x\n"})
    mounts = {"/bin": cmds.bin}
    for n in ("echo", "cp", "cat", "sh"):
        cmds.build(n)
    status, out = call(cmds, "make", tmp_path, mounts=mounts)
    assert status == 0, out
    assert (tmp_path / "c").read_text() == "x\nx\n", out
    assert out == "cp a b\ncat b b >c\necho done all\ndone all\n", out
    status, out = call(cmds, "make", tmp_path, mounts=mounts)
    assert status == 0 and out == "echo done all\ndone all\n", (status, out)


SCRIPT = """
PATH=/bin
export PATH
for i in 3 1 2; do echo line $i; done >list
sort list
cat list | sort -r | sed 's/line/row/' | wc -l
n=0
while test $n -lt 5; do n=`expr $n + 1`; done
echo n=$n
case $n in 5) echo five;; *) echo other;; esac
if grep -s 'line 2' list; then echo found; else echo missing; fi
(echo a; echo b) | egrep b
echo one >out; echo two >>out; cat <out
ls list out nothing 2>errs; echo status $?
cat errs | grep -c nothing
(sleep 1; echo background) >bg &
echo foreground
wait
cat bg
x=`cat out | wc -l`
echo $x lines
cat <<!
here $n
!
trap 'echo trapped' 2; (kill -2 $$; sleep 1); echo after
test 1 -gt 2 || echo or
set x y z; echo $# $2
exit 3
"""

SCRIPT_OUTPUT = """line 1
line 2
line 3
       3
n=5
five
found
b
one
two
list
out
status 0
1
foreground
background
2 lines
here 5
trapped
after
or
3 y
"""


def test_shell(cmds, tmp_path, timeout=200):
    # the subshell that sends the signal stays until it has arrived: PL500's sh loses the status of a child that has
    # ended when the signal comes between its end and wait() (await() leaves by longjmp and then waits for ever)
    for n in ("sh", "echo", "cat", "sort", "sed", "wc", "test", "expr", "grep", "egrep", "ls", "kill"):
        cmds.build(n)
    sleep = os.path.join(cmds.bin, "sleep")
    if not os.path.exists(sleep):
        o = cmds.compile("sleep", os.path.join(libccmd.SRC, "usr.bin", "sleep.c"))
        cmds.link("sleep", [o])
    work(tmp_path, {"script": SCRIPT})
    status, out = call(cmds, "sh", tmp_path, "script", mounts={"/bin": cmds.bin}, timeout=timeout)
    assert status == 3 and out == SCRIPT_OUTPUT, (status, out)


def test_interactive_shell(cmds, tmp_path):
    """the shell reads its commands from standard input and prompts nothing when that is not a terminal"""
    for n in ("sh", "echo"):
        cmds.build(n)
    status, out = call(cmds, "sh", tmp_path, mounts={"/bin": cmds.bin}, stdin="PATH=/bin\nfor w in x y; do echo $w; done\n")
    assert (status, out) == (0, "x\ny\n"), (status, out)


# ---- counter-check

def test_counter_pipe(tmp_path):
    """a libc whose pipe() gives the reading end twice: no pipeline of the shell works"""
    bad = libccmd.Commands(tmp_path, libcutil.Libc(tmp_path, edits={
        "z8001/sys/pipe.s": [("ld\t%2(r1),r3", "ld\t%2(r1),r2")]}))
    with pytest.raises((AssertionError, subprocess.TimeoutExpired)):
        test_shell(bad, tmp_path_work(tmp_path), timeout=30)


def tmp_path_work(tmp_path):
    d = tmp_path / "w"
    d.mkdir()
    return d
