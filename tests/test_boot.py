"""The boot program (usr/src/sys/z8001stand) reads /unix from the file system of the root disk and starts it (plan M3.5,
doc/kernel_build.md): a GIDE image built with tools/fs211.py, M8KBOOT and the U880 program of MUTOS-plus unchanged, on
the emulated A5120.16.  Each message of the boot program, and broken boot programs that do not get there."""
import os
import struct

import pytest

import aout
import bootdisk
import env
import fs211
import gide211
import kboot
import kbuild
import libcutil
import tc

pytestmark = pytest.mark.system

VERSION = "2.11 BSD UNIX (BSD 8000): BSD8000"
M8KBOOT_LIMIT = 60288           # M8KBOOT: the file ends at or below EB80
STAGE = 'gscreen "halt" 600000000'
UP = 'gscreen "init: done" 900000000'


@pytest.fixture(scope="module")
def chain(c1tools, tmp_path_factory):
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2).tools


def build(tmp_path_factory, chain, name, edits=None):
    d = tmp_path_factory.mktemp(name)
    kbuild.build(str(d), chain, edits=edits)
    return str(d / "boot"), str(d / "unix")


INIT = []                       # the host path of /etc/init, set by the fixture below


@pytest.fixture(scope="module", autouse=True)
def init(tmp_path_factory, chain):
    lib = libcutil.Libc(str(tmp_path_factory.mktemp("lib")))
    INIT[:] = [lib.program("init", [os.path.join(env.ROOT, "tests", "data", "kernel", "init.c")])]


@pytest.fixture(scope="module")
def kernel(tmp_path_factory, chain):
    return build(tmp_path_factory, chain, "kernel")


def boot(tmp_path, loader, image, em="em1024+mapper", options=(), after=(STAGE, "g 2000000", "screen"), **kw):
    """boot from a GIDE image whose unit 4 holds `image` -> the last screen"""
    disk = bootdisk.Disk(tmp_path / "machine", loader, image, **kw)
    return kboot.screen(disk.run(after, em=em, options=options))


def image(tmp_path, unix, files=()):
    return bootdisk.filesystem(str(tmp_path / "root.fs"), unix, files, init=INIT[0])


def started(screen, mem=1048576):
    assert VERSION in screen
    assert "phys mem  = %d\n" % mem in screen
    assert "init: done" in screen                   # the root is mounted and /etc/init ran from it
    assert "panic" not in screen


def test_size_of_the_boot_program(kernel):
    with open(kernel[0], "rb") as f:
        o = aout.read(f.read())
    size = len(o.text) + len(o.data)
    end = size + o.bss
    print("boot program: %d bytes in the file, BSS ends at %04X" % (size, end))
    assert size <= M8KBOOT_LIMIT
    assert end <= 0xB000                            # BC_HOME: the copy of boot.s and the header
    # the identification that M8KBOOT looks for: capability 4, root on a GIDE drive
    assert (o.text + o.data)[0x23E:0x253] == b"MUTOS-PLUS BSD8000 4\0"


@pytest.mark.parametrize("em,mem,memseed", [("em1024+mapper", 1048576, None), ("em1024+mapper+4m", 65472 * 64, None),
                                         ("em1024+mapper", 1048576, 4711), ("em1024+mapper+4m", 65472 * 64, 123456)])
def test_boot_from_disk(tmp_path, kernel, em, mem, memseed):
    options = ["--em-zufall", str(memseed)] if memseed else []
    started(boot(tmp_path, kernel[0], image(tmp_path, kernel[1]), em=em, options=options, after=(UP, "screen")), mem)


def test_unix_behind_many_entries(tmp_path, kernel):
    """the entry of /unix lies in a block of the root directory that the indirect block names"""
    files = [("/f%03d" % n, b"") for n in range(400)]
    path = str(tmp_path / "root.fs")
    with fs211.FileSystem.mkfs(path, bootdisk.ROOT_BLOCKS, inodes=512) as fs:
        for name, data in files:
            fs.create(name, data, 0o644)
        with open(kernel[1], "rb") as f:
            fs.create("/unix", f.read(), 0o755)
        fs.mkdir("/etc", 0o755)
        bootdisk.add_init(fs, INIT[0])
    with fs211.FileSystem.open(path) as fs:
        assert fs.stat("/").size > 4 * 1024
    with open(path, "rb") as f:
        started(boot(tmp_path, kernel[0], f.read(), after=(UP, "screen")))


def stopped(tmp_path, kernel, data, message, **kw):
    screen = boot(tmp_path, kernel[0], data, **kw)
    assert message in screen, screen
    assert VERSION not in screen


def test_no_file(tmp_path, kernel):
    stopped(tmp_path, kernel, image(tmp_path, None, [("/unix.old", b"x")]), "BSD 8000: no file /unix, halted")


def header(unix, offset, value):
    """the kernel with one word of its header changed"""
    with open(unix, "rb") as f:
        data = bytearray(f.read())
    struct.pack_into(">H", data, offset, value)
    return bytes(data)


@pytest.mark.parametrize("offset,value", [(0, 0x0107), (2, 0xC000), (2, 0x8001), (18, 0x7000), (4, 0xB000)],
                         ids=["magic", "base too large", "base not in pages", "overlay too large", "data too large"])
def test_wrong_magic_and_sizes(tmp_path, kernel, offset, value):
    stopped(tmp_path, kernel, image(tmp_path, header(kernel[1], offset, value)), "BSD 8000: /unix: wrong magic, halted")


def test_truncated_file(tmp_path, kernel):
    with open(kernel[1], "rb") as f:
        short = f.read()[:40000]
    stopped(tmp_path, kernel, image(tmp_path, short), "BSD 8000: /unix: wrong magic, halted")


def damaged(tmp_path, kernel, block, fsize=None):
    """the image with the first block of /unix at `block`, and the size of the file system `fsize`"""
    data = bytearray(image(tmp_path, kernel[1]))
    with fs211.FileSystem.open(str(tmp_path / "root.fs")) as fs:
        ino = fs.stat("/unix").number
    at = 1024 * ((ino + 31) // 16) + 64 * ((ino + 31) % 16) + 12        # di_addr[0] of the inode
    struct.pack_into(">I", data, at, block)
    if fsize:
        struct.pack_into(">I", data, 1024 + 2, fsize)
    return bytes(data)


def test_read_error(tmp_path, kernel):
    """a block behind the last sector of the drive: the U880 reports an error"""
    stopped(tmp_path, kernel, damaged(tmp_path, kernel, 9000, fsize=10000), "BSD 8000: disk read error, halted")


def test_bad_block_number(tmp_path, kernel):
    stopped(tmp_path, kernel, damaged(tmp_path, kernel, 100000), "BSD 8000: bad block number on the root disk, halted")


def test_no_file_system(tmp_path, kernel):
    stopped(tmp_path, kernel, bytes(64 * 1024), "BSD 8000: no file system on the root disk, halted")


def test_no_mapper(tmp_path, kernel):
    stopped(tmp_path, kernel, image(tmp_path, kernel[1]), "BSD 8000: no mapper, halted", em="em1024")


def test_without_the_mark_the_u880_does_not_start(tmp_path, kernel):
    """sector 1 of the root drive: without the mark mutoscpa does not release the U8001"""
    screen = boot(tmp_path, kernel[0], image(tmp_path, kernel[1]), mark=False, after=('gscreen "root disk:" 600000000', "screen"))
    assert "root disk: no file system" in screen
    assert VERSION not in screen


BROKEN = {
    "no indirect block": ("sys/z8001stand/load.c", "return (ind[(int)bn]);", "return ((long)0);"),
    "no split at 64 KB": ("sys/z8001stand/load.c", "if (m == 0 || m > n)", "if (1)"),
    "header counted as text": ("sys/z8001stand/load.c", "TEXTPHYS + off + skip - HEADSIZE", "TEXTPHYS + off + skip"),
    "partition not doubled to sectors": ("sys/z8001stand/load.c", "msg.mb_blk = (u_int)n * (DEV_BSIZE / MD_SECTOR);",
                                         "msg.mb_blk = (u_int)n;"),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_counter(tmp_path_factory, tmp_path, chain, name):
    path, old, new = BROKEN[name]
    broken = build(tmp_path_factory, chain, "broken", {path: [(old, new)]})
    with pytest.raises(AssertionError):
        started(boot(tmp_path, broken[0], image(tmp_path, broken[1]), after=("g 600000000", "screen")))
