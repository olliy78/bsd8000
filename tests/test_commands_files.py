"""The file commands of plan M4.5 (doc/commands.md): at least three typical calls and one error case each.  Owners, device
numbers and permissions for other users are things of a real kernel (doc/commands.md, "to be repeated on the kernel")."""
import os

import pytest

import bsdutil
import cmdutil

pytestmark = pytest.mark.system

NAMES = ["cat", "chgrp", "chmod", "chown", "cp", "dd", "df", "du", "echo", "find", "id", "ln", "ls", "mkdir", "mv", "rm",
         "rmdir", "sh", "test", "touch", "wc"]

LONGNAME = "a_name_with_many_more_than_fourteen_characters_in_it"


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    return cmdutil.System(tmp_path_factory.mktemp("sys"), NAMES)


def ok(system, tmp_path, *argv, out="", **kw):
    got = system.run(tmp_path, argv, **kw)
    assert (got.status, got.err) == (0, ""), got
    if out is not None:
        assert got.out == out, got
    return got.out


def fails(system, tmp_path, argv, status, err):
    got = system.run(tmp_path, argv)
    assert got.status == status and err in got.err + got.out, got


def mode(tmp_path, name):
    return os.lstat(tmp_path / name).st_mode & 0o7777


def test_cp(system, tmp_path):
    big = bytes(range(256)) * 700                                   # 179,200 bytes, all values
    cmdutil.files(tmp_path, {"a": "one\n", "big": big, "empty": "", "d/x": ""})
    ok(system, tmp_path, "cp", "a", "b")
    ok(system, tmp_path, "cp", "big", "big2")
    ok(system, tmp_path, "cp", "empty", "empty2")
    ok(system, tmp_path, "cp", "a", "big2", "d")
    ok(system, tmp_path, "cp", "a", LONGNAME)
    assert cmdutil.read(tmp_path, "b") == "one\n" and cmdutil.read(tmp_path, LONGNAME) == "one\n"
    assert (tmp_path / "d" / "big2").read_bytes() == big and (tmp_path / "empty2").read_bytes() == b""
    ok(system, tmp_path, "cp", "-r", "d", "copy")
    assert sorted(os.listdir(tmp_path / "copy")) == ["a", "big2", "x"]
    fails(system, tmp_path, ["cp", "nothing", "b"], 1, "nothing: No such file or directory")
    fails(system, tmp_path, ["cp", "a", "a"], 1, "are identical")


def test_mv(system, tmp_path):
    cmdutil.files(tmp_path, {"a": "1\n", "b": "2\n", "d/x": "", "e/y": ""})
    ok(system, tmp_path, "mv", "a", LONGNAME)
    assert cmdutil.read(tmp_path, LONGNAME) == "1\n" and not (tmp_path / "a").exists()
    ok(system, tmp_path, "mv", "b", LONGNAME, "d")
    assert sorted(os.listdir(tmp_path / "d")) == [LONGNAME, "b", "x"]
    ok(system, tmp_path, "mv", "e", "f")
    assert os.listdir(tmp_path / "f") == ["y"]
    fails(system, tmp_path, ["mv", "nothing", "z"], 1, "nothing")


def test_rm(system, tmp_path):
    cmdutil.files(tmp_path, {"a": "", "b": "", "d/x": "", "d/e/y": "", LONGNAME: ""})
    ok(system, tmp_path, "rm", "a", "b", LONGNAME)
    ok(system, tmp_path, "rm", "-f", "nothing")
    ok(system, tmp_path, "rm", "-r", "d")
    assert os.listdir(tmp_path) == []
    ok(system, tmp_path, "rm", "nothing")               # rm.c: -f is set when standard input is no terminal
    (tmp_path / "d").mkdir()
    ok(system, tmp_path, "rm", "d")                     # silent for the same reason, and the directory stays
    assert (tmp_path / "d").is_dir()
    fails(system, tmp_path, ["rm", "-z", "d"], 1, "rm: illegal option -- z")
    fails(system, tmp_path, ["rm"], 1, "rm: usage: rm [-Rrif] file ...")


def test_rm_on_a_terminal(system, tmp_path):
    status, out = bsdutil.terminal(system.root + "/bin/rm", tmp_path, [], options=())
    assert status == 1 and b"usage" in out, (status, out)
    status, out = bsdutil.terminal(system.root + "/bin/sh", tmp_path,
                                   [(b"# ", b"/bin/rm nothing; echo st $?\n"), (b"st ", b"\004")],
                                   options=("-r", system.root), timeout=20)
    assert status == 0 and b"rm: nothing nonexistent\nst 1\n" in out, (status, out)


def test_ln(system, tmp_path):
    cmdutil.files(tmp_path, {"a": "1\n", "d/x": ""})
    ok(system, tmp_path, "ln", "a", "h")
    assert os.stat(tmp_path / "a").st_ino == os.stat(tmp_path / "h").st_ino
    ok(system, tmp_path, "ln", "-s", "a", "s")
    assert os.readlink(tmp_path / "s") == "a"
    ok(system, tmp_path, "ln", "a", "d")
    assert cmdutil.read(tmp_path, "d/a") == "1\n"
    fails(system, tmp_path, ["ln", "a", "h"], 1, "h: File exists")
    fails(system, tmp_path, ["ln", "nothing", "z"], 1, "nothing")


def test_ls(system, tmp_path):
    cmdutil.files(tmp_path, {"d/one": "1\n", "d/two": "22\n" * 2000, "d/.hidden": "", "d/sub/x": "", "d/" + LONGNAME: ""})
    os.symlink("one", tmp_path / "d" / "s")
    listed = [".hidden", LONGNAME, "one", "s", "sub", "two"]                   # the superuser gets -A
    assert ok(system, tmp_path, "ls", "d", out=None).split() == listed
    assert ok(system, tmp_path, "ls", "-a", "d", out=None).split() == [".", ".."] + listed
    assert ok(system, tmp_path, "ls", "-F", "d", out=None).split() == [".hidden", LONGNAME, "one", "s@", "sub/", "two"]
    assert ok(system, tmp_path, "ls", "-r", "d", out=None).split() == listed[::-1]
    long = ok(system, tmp_path, "ls", "-l", "d", out=None).splitlines()
    assert long[0].startswith("total ") and [x.split()[-1] for x in long[1:]] == listed[:3] + ["one", "sub", "two"], long
    two = long[-1].split()
    assert two[0].startswith("-rw") and two[3] == "6000", long
    assert long[4].endswith("s -> one") and long[5].startswith("drwx"), long
    fails(system, tmp_path, ["ls", "nothing"], 0, "nothing not found")          # ls.c exits 0


def test_ls_many_entries(system, tmp_path):
    """500 names of 27 characters; ls holds them all in its 64 KB, and 700 are too many"""
    names = ["entry_with_a_long_name_%04d" % i for i in range(500)]
    cmdutil.files(tmp_path, {"d/" + n: "" for n in names})
    assert ok(system, tmp_path, "ls", "d", out=None).split() == names
    assert len(ok(system, tmp_path, "ls", "-l", "d", out=None).splitlines()) == 501
    got = system.sh(tmp_path, "ls d | wc -l; du -a d | wc -l\n")
    assert got.out.split() == ["500", "501"], got
    cmdutil.files(tmp_path, {"d/x%s%04d" % (LONGNAME, i): "" for i in range(400)})
    fails(system, tmp_path, ["ls", "-l", "d"], 1, "ls: out of memory")


def test_mkdir_rmdir(system, tmp_path):
    ok(system, tmp_path, "mkdir", "a", "b", LONGNAME)
    ok(system, tmp_path, "mkdir", "-p", "c/d/e")
    ok(system, tmp_path, "mkdir", "-m", "700", "m")
    assert mode(tmp_path, "m") == 0o700 and (tmp_path / "c" / "d" / "e").is_dir()
    fails(system, tmp_path, ["mkdir", "a"], 1, "mkdir: a: File exists")
    fails(system, tmp_path, ["mkdir", "x/y"], 1, "x/y: No such file or directory")
    ok(system, tmp_path, "rmdir", "a", "b", LONGNAME)
    ok(system, tmp_path, "rmdir", "c/d/e")
    ok(system, tmp_path, "rmdir", "c/d")
    assert sorted(os.listdir(tmp_path)) == ["c", "m"]
    cmdutil.files(tmp_path, {"c/f": ""})
    fails(system, tmp_path, ["rmdir", "c"], 1, "rmdir: c: Directory not empty")


def test_chmod(system, tmp_path):
    cmdutil.files(tmp_path, {"a": "", "d/b": ""})
    ok(system, tmp_path, "chmod", "600", "a")
    assert mode(tmp_path, "a") == 0o600
    ok(system, tmp_path, "chmod", "u+x,go=r", "a")
    assert mode(tmp_path, "a") == 0o744
    ok(system, tmp_path, "chmod", "-R", "a+x", "d")
    assert mode(tmp_path, "d/b") & 0o111 == 0o111
    got = system.sh(tmp_path, "chmod 4755 a; ls -l a; chmod 1777 d; ls -ld d\n")      # set-id bits: m8krun keeps them
    assert [x.split()[0] for x in got.out.splitlines()] == ["-rwsr-xr-x", "drwxrwxrwt"], got
    fails(system, tmp_path, ["chmod", "600", "nothing"], 1, "nothing")
    fails(system, tmp_path, ["chmod", "u+q", "a"], 255, "chmod: invalid mode")


def listing(system, tmp_path, name):
    """owner and group of `name` as ls -lg shows them"""
    return ok(system, tmp_path, "ls", "-lg", name, out=None).split()[2:4]


def test_chown_chgrp(system, tmp_path):
    """m8krun keeps owners in its own table: they hold within one run"""
    cmdutil.files(tmp_path, {"a": "", "d/b": ""})
    got = system.sh(tmp_path, "chown daemon a; ls -lg a; chgrp operator a; ls -lg a; chown operator.kmem a; ls -lg a\n"
                              "chown -R daemon d; ls -lg d/b; chgrp -R tty d; ls -lg d/b\n")
    words = [x.split()[2:4] for x in got.out.splitlines()]
    assert got.status == 0 and words[0][0] == "daemon" and words[1] == ["daemon", "operator"], got
    assert words[2] == ["operator", "kmem"] and words[3][0] == "daemon" and words[4] == ["daemon", "tty"], got
    fails(system, tmp_path, ["chown", "nobody_at_all", "a"], 255, "unknown user id")
    fails(system, tmp_path, ["chgrp", "no_group", "a"], 255, "chgrp: no_group: unknown group")


def test_touch(system, tmp_path):
    cmdutil.files(tmp_path, {"old": "x\n"})
    os.utime(tmp_path / "old", (1000000, 1000000))
    ok(system, tmp_path, "touch", "new", LONGNAME)
    assert cmdutil.read(tmp_path, "new") == "" and (tmp_path / LONGNAME).exists()
    ok(system, tmp_path, "touch", "old")
    assert os.stat(tmp_path / "old").st_mtime > 2000000 and cmdutil.read(tmp_path, "old") == "x\n"
    ok(system, tmp_path, "touch", "-c", "absent")
    assert not (tmp_path / "absent").exists()
    fails(system, tmp_path, ["touch", "x/y"], 1, "x/y")


def test_find(system, tmp_path):
    cmdutil.files(tmp_path, {"d/a.c": "x" * 2000, "d/b.h": "", "d/sub/c.c": "", "d/sub/" + LONGNAME: ""})
    os.utime(tmp_path / "d" / "b.h", (1000000, 1000000))
    got = ok(system, tmp_path, "find", "d", "-name", "*.c", "-print", out=None).split()
    assert sorted(got) == ["d/a.c", "d/sub/c.c"]
    assert ok(system, tmp_path, "find", "d", "-type", "d", "-print", out=None).split() == ["d", "d/sub"]
    assert ok(system, tmp_path, "find", "d", "-size", "+2", "-type", "f", "-print", out="d/a.c\n")
    got = ok(system, tmp_path, "find", "d", "-type", "f", "-newer", "d/b.h", "!", "-name", "*.c", "-print", out=None).split()
    assert got == ["d/sub/" + LONGNAME]
    got = ok(system, tmp_path, "find", "d/sub", "-name", "c.c", "-exec", "echo", "found", "{}", ";", out=None)
    assert got == "found d/sub/c.c\n"
    fails(system, tmp_path, ["find", "d", "-frobnicate"], 1, "find: bad option")


def test_du(system, tmp_path):
    cmdutil.files(tmp_path, {"d/a": "x" * 2000, "d/e/b": "y" * 70000})
    a = ok(system, tmp_path, "du", "-a", "d", out=None).split("\n")[:-1]
    assert [x.split("\t")[1] for x in a] == ["d/a", "d/e/b", "d/e", "d"], a
    assert int(a[1].split("\t")[0]) >= 69
    assert ok(system, tmp_path, "du", "d", out=None).split() == [a[2].split("\t")[0], "d/e", a[3].split("\t")[0], "d"]
    assert ok(system, tmp_path, "du", "-s", "d", out=a[3] + "\n")
    got = system.run(tmp_path, ["du", "nothing"])
    assert "nothing" in got.err, got


def test_dd(system, tmp_path):
    cmdutil.files(tmp_path, {"f": "abcdefgh" * 200})
    got = system.run(tmp_path, ["dd", "if=f", "of=g", "bs=512"])
    assert got.status == 0 and got.err.startswith("3+1 records in\n3+1 records out\n"), got
    assert cmdutil.read(tmp_path, "g") == "abcdefgh" * 200
    got = system.run(tmp_path, ["dd", "if=f", "bs=4", "count=1", "conv=swab"])
    assert got.out == "badc", got
    got = system.run(tmp_path, ["dd", "if=f", "bs=1", "skip=6", "count=4", "conv=ucase"])
    assert got.out == "GHAB", got
    got = system.run(tmp_path, ["dd", "ibs=100", "obs=1k"], stdin="z" * 250)
    assert got.out == "z" * 250 and got.err.startswith("2+1 records in\n0+1 records out\n"), got
    fails(system, tmp_path, ["dd", "if=nothing"], 1, "nothing: No such file or directory")
    fails(system, tmp_path, ["dd", "bogus=1"], 1, "bad arg: bogus=1")


def test_df(system, tmp_path):
    out = ok(system, tmp_path, "df", "/", out=None).splitlines()
    assert out[0].split() == ["Filesystem", "1K-blocks", "Used", "Avail", "Capacity", "Mounted", "on"], out
    assert out[1].split()[-1] == "/", out
    assert ok(system, tmp_path, "df", out=None).splitlines()[0] == out[0]
    assert "iused" in ok(system, tmp_path, "df", "-i", "/", out=None).splitlines()[0]
    fails(system, tmp_path, ["df", "nothing"], 0, "df: nothing: No such file or directory")     # df.c exits 0


def test_id(system, tmp_path):
    assert ok(system, tmp_path, "id", out=None).startswith("uid=0(root) gid=1(daemon)")
    assert ok(system, tmp_path, "id", "-u", out="0\n")
    assert ok(system, tmp_path, "id", "-un", "operator", out=None) == "operator\n"
    got = system.sh(tmp_path, "whoami; groups; groups operator\n")     # shell scripts without "#!"
    assert (got.status, got.out, got.err) == (0, "root\ndaemon\noperator\n", ""), got
    fails(system, tmp_path, ["id", "nobody_at_all"], 1, "id: nobody_at_all: No such user")
