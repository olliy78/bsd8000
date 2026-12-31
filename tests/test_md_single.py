"""The first programs of PL500 on the kernel (plan M4.5 with M3.5): the root file system of tools/cmdbuild.py on a GIDE
drive, the real /etc/init, which goes to single user because its argument does not begin with "-", and /bin/sh on the
console."""
import os
import subprocess

import pytest

import bootdisk
import cmdbuild
import env
import fs211
import gide211
import kboot
import kbuild
import tc

pytestmark = pytest.mark.system

NAMES = ["init", "sh", "echo", "ls", "cat", "cp", "cmp", "rm", "sync"]
# the marks are written with quotes, so that the line as typed does not contain them
COMMANDS = [
    ('echo one two >/tmp/f; cat /tmp/f; echo done"1"', "done1"),
    ('cp /tmp/f /tmp/g; cmp /tmp/f /tmp/g && echo sa"m"e; ls /tmp; echo done"2"', "done2"),
    ('cat /tmp/f | cat | cat >/tmp/h; cmp /tmp/h /tmp/f && echo pi"p"ed; rm /tmp/g; ls /bin; sync; echo done"3"',
     "done3"),
]


@pytest.fixture(scope="module")
def session(c1tools, tmp_path_factory):
    """-> (the screens after each command, the root image afterwards)"""
    d = tmp_path_factory.mktemp("single")
    tools = tc.build_toolchain(str(d / "chain"), stages=2).tools
    kbuild.build(str(d / "k"), tools)
    path = str(d / "root.img")
    cmdbuild.Builder(str(d / "commands")).image(path, NAMES, blocks=bootdisk.ROOT_BLOCKS)
    with fs211.FileSystem.open(path, writable=True) as fs:
        with open(str(d / "k" / "unix"), "rb") as f:
            fs.create("/unix", f.read(), 0o755)
    with open(path, "rb") as f:
        disk = bootdisk.Disk(d / "machine", str(d / "k" / "boot"), f.read())
    after = ['gscreen "# " 900000000', "screen"]
    for line, mark in COMMANDS:
        after += ["keys %s\\r" % line, 'gscreen "%s" 900000000' % mark, "g 3000000", "screen"]
    log = disk.run(after + ["g 30000000"], timeout=1800)        # sync() only starts the writes
    out = str(d / "after.img")
    with open(out, "wb") as f:
        f.write(gide211.read(gide211.load(disk.platte), 4, count=bootdisk.ROOT_BLOCKS * 2))
    return ["\n".join(s) for s in kboot.screens(log)], out


def lines(session):
    """every line of every screen"""
    return [line for screen in session[0] for line in screen.split("\n")]


def test_init_reaches_the_shell(session):
    assert any(line.startswith("# ") for line in lines(session)), session[0][-1]
    assert not any("panic" in line for line in lines(session)), session[0][-1]


@pytest.mark.parametrize("want", ["one two", "done1", "same", "done2", "piped", "done3"])
def test_output(session, want):
    assert want in lines(session), session[0][-1]


def test_files_on_the_disk(session):
    with fs211.FileSystem.open(session[1]) as fs:
        assert fs.read("/tmp/f") == b"one two\n" and fs.read("/tmp/h") == b"one two\n"
        assert "g" not in fs.listdir("/tmp")
        assert fs.check() == []
