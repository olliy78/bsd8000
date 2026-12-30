"""The disk driver on the whole machine (plan M3.5, without M3.4): a kernel whose startup() runs tests/data/md/mdtry.c
in the place of the first function of M3.4, booted from a GIDE disk.  The data are compared with the disk image on the
host and with dumps of physical memory; errors come from the unchanged U880 program."""
import os
import re
import struct

import pytest

import bootdisk
import env
import gide211
import kboot
import kbuild
import tc

pytestmark = pytest.mark.system

ASIZE, BSIZE, HDSIZE = 11904, 4096, 16000
CROSS = 0x0BF400                # physical: 8 KB from here; the first 4 KB of them cross 0C0000
AFTER = 0x0C8000


def pattern(seed, n):
    return b"".join(struct.pack(">H", (seed + 13 * i) & 0xFFFF) for i in range(n // 2))


def edits(extra=None):
    with open(os.path.join(env.ROOT, "tests", "data", "md", "mdtry.c"), encoding="ascii") as f:
        code = f.read()
    out = {"sys/z8001/machdep2.c": [("saveseg5(seg5);\t\t/* must be done before clear() is called */", "mdtry();"),
                                    ("/*\n * The registers: of the caller", code + "/*\n * The registers: of the caller"),
                                    ('#include "systm.h"', '#include "systm.h"\n#include "disklabel.h"\n#include "disk.h"')]}
    # the interrupt handlers call savemap() and restormap() of M3.4: nothing to save without its windows
    with open(os.path.join(env.ROOT, "usr/src/sys/z8001/stubs.c"), encoding="ascii") as f:
        stubs = f.read()
    nomap = [(old, old.split(" {")[0] + " {}") for old in ('savemap() { panic("savemap"); }',
                                                           'restormap() { panic("restormap"); }') if old in stubs]
    if nomap:
        out["sys/z8001/stubs.c"] = nomap
    for name, changes in (extra or {}).items():
        out[name] = out.get(name, []) + changes
    return out


@pytest.fixture(scope="module")
def chain(c1tools, tmp_path_factory):
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2).tools


class Result:
    def __init__(self, disk, log):
        self.log = log
        self.screen = "\n".join("\n".join(s) for s in kboot.screens(log))
        self.image = gide211.load(disk.platte)

    def said(self, name):
        """[(error flag, b_error, resid)] of the requests called `name`, as on the last screens"""
        found = re.findall(r"^(\d+) %s: err (\d) (\d+) resid (\d+)" % name, self.screen, re.M)
        lines = {int(f[0]): tuple(int(x) for x in f[1:]) for f in found}
        return [lines[n] for n in sorted(lines)]

    def dump(self, address):
        found = re.findall(r"em:%05X +((?:[0-9A-F]{2} )+)" % address, self.log)
        return bytes(int(x, 16) for x in found[-1].split()) if found else None


def run(tmp_path_factory, chain, name, extra=None, wait=600000000):
    """`wait`: instructions that the debugger waits for a line; a broken kernel may never print it"""
    d = tmp_path_factory.mktemp(name)
    kbuild.build(str(d / "k"), chain, edits=edits(extra))
    root = bytearray(bootdisk.filesystem(str(d / "root.fs"), str(d / "k" / "unix")))
    disk = bootdisk.Disk(d / "machine", str(d / "k" / "boot"), bytes(root))
    image = gide211.load(disk.platte)
    gide211.write(image, 4, pattern(0x4000, 8192), first=2000, root_mark=False)
    gide211.save(disk.platte, image)
    # the screens in two halves: the first requests scroll away
    after = ['gscreen "queued: err" %d' % wait, "screen", 'gscreen "mdtry done" %d' % wait, "screen",
             "d em:%X 16" % CROSS, "d em:%X 16" % (CROSS + 0xC00 - 16), "d em:%X 16" % (CROSS + 0xC00),
             "d em:%X 16" % (CROSS + 0x2000 - 16), "d em:%X 16" % AFTER]
    return Result(disk, disk.run(after, timeout=900))


@pytest.fixture(scope="module")
def result(tmp_path_factory, chain):
    r = run(tmp_path_factory, chain, "mdtry")
    assert "mdtry done" in r.screen, r.screen
    return r


WBUF = pattern(0, 0)[:0] + b"".join(struct.pack(">H", (i * 7 + 0x1234) & 0xFFFF) for i in range(1024))


def test_sizes(result):
    assert "sizes %d %d -1" % (ASIZE, BSIZE) in result.screen


def check_write_and_read_back(r):
    assert r.said("write") == [(0, 0, 0)] and r.said("read") == [(0, 0, 0)], r.screen
    assert "readback 0 wrong" in r.screen
    assert gide211.read(r.image, 4, first=ASIZE + 10, count=4) == WBUF


def test_write_and_read_back(result):
    check_write_and_read_back(result)


def check_boundary(r):
    data = pattern(0x4000, 8192)
    for offset in (0, 0xC00 - 16, 0xC00, 0x2000 - 16):
        assert r.dump(CROSS + offset) == data[offset:offset + 16], "%X" % (CROSS + offset)
    assert gide211.read(r.image, 4, first=3000, count=16) == data


def test_across_a_64_kb_boundary(result):
    assert result.said("cross in") == [(0, 0, 0)] and result.said("cross out") == [(0, 0, 0)]
    check_boundary(result)


def test_queue(result):
    assert result.said("queued") == [(0, 0, 0)] * 4
    for i in range(4):
        assert gide211.read(result.image, 4, first=ASIZE + 200 - 40 * i, count=1) == WBUF[:512]


def test_ends_of_a_partition_and_sector_1(result):
    assert result.said("last") == [(0, 0, 512)]
    assert result.said("end") == [(0, 0, 1024)]
    assert result.said("behind") == [(1, 22, 0)]
    assert result.said("sector1") == [(1, 30, 0)]
    assert gide211.read(result.image, 4, first=1, count=1) == gide211.mark()


def test_errors_of_the_u880(result):
    assert result.said("beyond") == [(1, 5, 512)]
    assert result.said("nodrive") == [(1, 5, 512)]
    assert "md4c: hard error sn16500 status C0" in result.screen
    assert "md6a: hard error sn0 status C0" in result.screen
    assert result.said("after") == [(0, 0, 0)]
    assert result.dump(AFTER) == WBUF[:16]


COUNTER = {
    "another vector": ({"sys/z8001/mbx.h": [("V_DISK\t\t0x0A", "V_DISK\t\t0x0C")]},
                       check_write_and_read_back),
    "block in the upper word": ({"sys/z8001/md.c": [("mdmsg.mb_blkh = 0;\n\tmdmsg.mb_blk = (u_int)sn;",
                                                     "mdmsg.mb_blkh = (u_int)sn;\n\tmdmsg.mb_blk = 0;")]},
                                check_write_and_read_back),
    "no split at 64 KB": ({"sys/z8001/md.c": [("if (room != 0 && cnt > room) {", "if (0) {")]}, check_boundary),
}


@pytest.mark.parametrize("name", sorted(COUNTER))
def test_counter(tmp_path_factory, chain, name):
    extra, check = COUNTER[name]
    broken = run(tmp_path_factory, chain, "broken", extra, wait=150000000)
    with pytest.raises(AssertionError):
        check(broken)
