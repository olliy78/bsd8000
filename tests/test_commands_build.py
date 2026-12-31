"""./mk commands (plan M4.5): every command of tools/cmdbuild.py builds with separate I and D space, and the root file
system image made from the installed tree is sound and holds what single user work needs."""
import os
import re

import pytest

import cmdbuild
import cmdutil
import fs211
import tc

pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    directory = tmp_path_factory.mktemp("build")
    builder = cmdbuild.Builder(directory, cmdutil.toolset(), jobs=3)
    image = str(directory / "root.img")
    entries = builder.image(image)
    return builder, entries, image


@pytest.mark.parametrize("name", cmdbuild.PROGRAMS)
def test_program(built, name):
    builder, entries, _ = built
    program = builder.build(name)
    with open(program, "rb") as f:
        assert f.read(2) == b"\xe8\x11", "separate I and D space, no overlays"
    text, data, bss = tc.sizes(program)
    assert 0 < text < 0x10000 and data + bss < 0xf000, (text, data, bss)
    p = cmdbuild.PROGRAMS[name]
    for path in (p.path,) + tuple(p.links):
        assert os.path.isfile(builder.dir + "/root" + path), path


def test_image(built):
    builder, entries, image = built
    fs = fs211.FileSystem.open(image)
    try:
        assert fs.check() == [], fs.check()
        for path, (kind, value, mode, gid) in entries.items():
            st = fs.stat(path)
            assert (st.mode & 0o7777, st.uid, st.gid) == (mode, 0, gid) or kind == "l", (path, oct(st.mode))
        assert fs.stat("/bin/[").number == fs.stat("/bin/test").number
        assert fs.stat("/sbin/halt").number == fs.stat("/sbin/reboot").number
        assert fs.stat("/.profile").number == fs.stat("/root/.profile").number
        with open(builder.dir + "/root/bin/sh", "rb") as f:
            assert fs.read("/bin/sh") == f.read()
        for path in ("/etc/init", "/etc/rc", "/etc/passwd", "/etc/group", "/etc/ttys", "/etc/fstab", "/bin/sh"):
            assert fs.exists(path), path
        passwd = fs.read("/etc/passwd").decode("ascii")
        assert re.search(r"(?m)^root:\*:0:1:[^:]*:/root:", passwd), passwd
    finally:
        fs.close()


def test_devices(built):
    """the majors of the table agree with usr/src/sys/z8001/conf.c"""
    _, entries, image = built
    with open(os.path.join(tc.env.ROOT, "usr/src/sys/z8001/conf.c"), encoding="latin-1") as f:
        text = f.read()
    devices = {name: (kind, major, minor) for name, kind, major, minor, _, _ in cmdbuild.DEVICES}
    majors = {}
    for table, kind in (("bdevsw", "b"), ("cdevsw", "c")):
        body = re.search(r"%s\s*\[\]\s*=\s*\{(.*?)\n\};" % table, text, re.S).group(1)
        majors.update({(kind, name): int(n) for name, n in re.findall(r"/\* (\w+) = (\d+)", body)})
    drivers = {"console": "cn", "mem": "mem", "kmem": "mem", "null": "mem", "zero": "mem", "tty": "tty",
               "klog": "log", "errlog": "log", "stdin": "fd", "stdout": "fd", "stderr": "fd"}
    for name, (kind, major, _) in devices.items():
        assert majors[kind, drivers.get(name, "md")] == major, name
    fs = fs211.FileSystem.open(image)
    try:
        for name, (kind, major, minor) in devices.items():
            st = fs.stat("/dev/" + name)
            assert st.mode & 0o170000 == {"b": 0o060000, "c": 0o020000}[kind], name
            assert fs.rdev(st) == (major, minor), name
    finally:
        fs.close()


def test_unknown_program():
    with pytest.raises(SystemExit) as e:
        cmdbuild.main(["no_such_program"])
    assert e.value.code == 2
