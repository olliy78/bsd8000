"""The programs of PL500 as the reference for tools/fs211.py: mkfs, fsck, icheck, dcheck and ncheck, compiled from the
unchanged sources with our tool chain and run under m8krun --abi bsd on image files.

fsck expects a device: for a plain file it asks "file is not a block or character device; OK?".  It is therefore run
without -n, which would answer that with no and check nothing, and gets "y" for this question and "n" for all others on
its standard input.  -f checks a file system that is marked clean.  /etc/fstab must exist."""
import os
import re
import shutil
import struct

import pytest

import fs211
import fs211util
import libccmd
import libcutil
from fs211 import BSIZE, FileSystem
from test_fs211 import random_tree

pytestmark = pytest.mark.system

PROGRAMS = {
    "mkfs": ("sbin/mkfs", ["mkfs.c"]),
    "fsck": ("sbin/fsck", ["dir.c", "inode.c", "main.c", "pass1.c", "pass1b.c", "pass2.c", "pass3.c", "pass4.c",
                           "pass5.c", "setup.c", "utilities.c"]),
    "icheck": ("sbin/icheck", ["icheck.c"]), "dcheck": ("sbin/dcheck", ["dcheck.c"]),
    "ncheck": ("sbin/ncheck", ["ncheck.c"]),
}


class Pl500:
    def __init__(self, directory):
        self.dir = str(directory)
        self.commands = libccmd.Commands(os.path.join(self.dir, "build"))
        self.paths = {}
        self.etc = os.path.join(self.dir, "etc")
        os.makedirs(self.etc)
        with open(os.path.join(self.etc, "fstab"), "w") as f:
            f.write("/dev/null:/:ufs:rw:1:1\n")

    def run(self, name, cwd, args, stdin=""):
        if name not in self.paths:
            directory, files = PROGRAMS[name]
            objects = [self.commands.compile(name, p)
                       for p in self.commands.sources(name, directory, files).values()]
            self.paths[name] = self.commands.link(name, objects)
        return libcutil.run(self.paths[name], cwd, args, mounts={"/etc": self.etc}, stdin=stdin, timeout=600)

    def fsck(self, image):
        """check a copy of `image` -> (status, output, whether fsck wrote to it)"""
        work = os.path.join(self.dir, "fsck")
        os.makedirs(work, exist_ok=True)
        copy = os.path.join(work, "img")
        shutil.copy(str(image), copy)
        status, out = self.run("fsck", work, ["-f", "/w/img"], stdin="y\n" + "n\n" * 200)
        with open(str(image), "rb") as a, open(copy, "rb") as b:
            written = a.read() != b.read()
        assert "not a block or character device" in out and "Phase 1" in out or "Size check" in out, out
        return status, out, written

    def assert_clean(self, image):
        """fsck finds nothing and writes nothing; its counts are ours"""
        with FileSystem.open(str(image)) as fs:
            assert fs.sb.flags & fs211.MNT_CLEAN, "mark the image clean first, else fsck does"
            files = fs.ninodes - fs.sb.tinode - 1
            free = fs.sb.tfree
            used = fs.sb.fsize - fs.sb.isize - free
        status, out, written = self.fsck(image)
        assert status == 0 and not written, (status, out)
        assert out.count("?") == 1, out               # the one question about the plain file
        assert "%d files, %d used, %d free" % (files, used, free) in out, out


@pytest.fixture(scope="module")
def pl500(seed, tmp_path_factory):
    return Pl500(tmp_path_factory.mktemp("pl500"))


# --------------------------------------------------------------------------------------------------------- mkfs

def theirs(pl500, directory, blocks, *args):
    """an image of PL500's mkfs -> (bytes, padded to the size of the file system; the time it wrote)"""
    status, out = pl500.run("mkfs", directory, ["-s", str(blocks)] + list(args) + ["/w/pl500"])
    assert status == 0, out
    with open(os.path.join(str(directory), "pl500"), "rb") as f:
        data = f.read()
    # mkfs writes no block behind the last one it uses
    assert len(data) <= blocks * BSIZE and len(data) % BSIZE == 0
    return data + bytes(blocks * BSIZE - len(data)), struct.unpack_from(">I", data, BSIZE + 414)[0]


CASES = [(2000, []), (8192, []), (600, ["-i", "1024"]), (3000, ["-i", "2048", "-m", "5", "-n", "33"]),
         (64, ["-i", "65535"]), (1500, ["-m", "1", "-n", "1"]), (2400, ["-n", "2000", "-m", "7"])]


@pytest.mark.parametrize("blocks,args", CASES)
def test_mkfs_gives_the_same_bytes(pl500, tmp_path, blocks, args):
    want, when = theirs(pl500, tmp_path, blocks, *args)
    options = dict(zip(args[::2], map(int, args[1::2])))
    with FileSystem.mkfs(str(tmp_path / "ours"), blocks, options.get("-i", 4096), options.get("-m", 2),
                         options.get("-n", 100), when=when):
        pass
    got = (tmp_path / "ours").read_bytes()
    differ = sorted({i // BSIZE for i in range(len(want)) if got[i] != want[i]})
    assert len(got) == len(want) and not differ, "blocks that differ: %s" % differ[:10]


def test_counter_mkfs_with_another_interleave(pl500, tmp_path):
    want, when = theirs(pl500, tmp_path, 2000)
    with FileSystem.mkfs(str(tmp_path / "ours"), 2000, gap=3, when=when):
        pass
    got = (tmp_path / "ours").read_bytes()
    differ = {i // BSIZE for i in range(len(want)) if got[i] != want[i]}
    assert 1 in differ and len(differ) > 5


def test_image_of_pl500_mkfs(pl500, tmp_path):
    """their image, which ends behind the last used block: clean for us, and can be filled"""
    status, out = pl500.run("mkfs", tmp_path, ["-s", "2000", "/w/pl500"])
    assert status == 0, out
    with FileSystem.open(str(tmp_path / "pl500"), writable=True) as fs:
        assert fs.check() == []
        fs.create("/f", bytes(range(256)) * 500)
        fs.set_clean()
        assert fs.check() == []
    pl500.assert_clean(tmp_path / "pl500")


# --------------------------------------------------------------------------------------------------------- fsck

@pytest.fixture(scope="module")
def base(tmp_path_factory):
    path = tmp_path_factory.mktemp("fs211") / "base"
    fs211util.build(path)
    return path


def test_fsck_finds_the_base_image_clean(pl500, base):
    pl500.assert_clean(base)
    out = pl500.fsck(base)[1]          # none of the texts the tests below look for appears without damage
    assert [d[2] for d in fs211util.DAMAGES.values() if d[2] and d[2] in out] == []


def test_fsck_marks_an_image_without_the_clean_flag(pl500, tmp_path):
    fs211util.build(tmp_path / "img", clean=False)
    status, out, written = pl500.fsck(tmp_path / "img")
    assert written and "Marking file system clean" in out, out


@pytest.mark.parametrize("name", sorted(n for n, d in fs211util.DAMAGES.items() if d[2]))
def test_fsck_finds_the_damage(pl500, base, tmp_path, name):
    fs211util.damage(base, tmp_path / "bad", name)
    status, out, _ = pl500.fsck(tmp_path / "bad")
    assert fs211util.DAMAGES[name][2] in out, (status, out)


def test_fsck_does_not_check_the_free_inode_count(pl500, base, tmp_path):
    """one thing `check` reports and fsck of PL500 does not (it prints it only with -d)"""
    fs211util.damage(base, tmp_path / "bad", "free_inode_count")
    status, out, written = pl500.fsck(tmp_path / "bad")
    assert (status, written) == (0, False) and out.count("?") == 1, out


def test_fsck_rejects_the_last_inode(pl500, tmp_path, monkeypatch):
    """PL500's fsck takes an entry with the highest inode number for damaged (dircheck: d_ino < imax).  The kernel
    hands that inode out, the tool does not."""
    real = FileSystem.ninodes
    with FileSystem.mkfs(str(tmp_path / "img"), 100, bytes_per_inode=65535, clean=True) as fs:
        for i in range(12):
            fs.create("/f%d" % i)
        monkeypatch.setattr(FileSystem, "ninodes", property(lambda s: real.fget(s) + (s._depth > 0)))
        fs.create("/last")
        monkeypatch.setattr(FileSystem, "ninodes", real)
        assert fs.namei("/last") == 16
    status, out, _ = pl500.fsck(tmp_path / "img")
    assert "DIRECTORY CORRUPTED" in out, out


def test_counter_harness_sees_a_damaged_image(pl500, base, tmp_path):
    """assert_clean() is not satisfied by any run of fsck"""
    fs211util.damage(base, tmp_path / "bad", "free_block_count")
    with pytest.raises(AssertionError, match="FREE BLK COUNT WRONG IN SUPERBLOCK"):
        pl500.assert_clean(tmp_path / "bad")


@pytest.mark.parametrize("number", range(3))
def test_fsck_on_random_trees(pl500, tmp_path, number):
    random_tree(tmp_path / "img", number, phases=3)
    with FileSystem.open(str(tmp_path / "img"), writable=True) as fs:
        fs.set_clean()
    pl500.assert_clean(tmp_path / "img")


def large(path):
    """files at every level of indirection, a large directory, a full free list chain"""
    with FileSystem.mkfs(str(path), 4000, bytes_per_inode=2048, clean=True) as fs:
        fs.create("/double", bytes(range(256)) * 1500)             # 375 KB
        fs.create("/sparse")
        fs.write("/sparse", b"end", (4 + 256 + 3 * 256 + 7) * BSIZE)
        fs.create("/triple")
        fs.write("/triple", b"end", (4 + 256 + 65536 + 65536 + 256 + 1) * BSIZE)
        fs.mkdir("/many")
        for i in range(300):
            fs.create("/many/a-rather-long-name-of-a-file-%03d" % i, b"x" * i)
        fs.truncate("/double", 270 * BSIZE + 1)
        assert fs.check() == []


def test_fsck_on_large_files(pl500, tmp_path):
    large(tmp_path / "img")
    pl500.assert_clean(tmp_path / "img")


# ---------------------------------------------------------------------------------------- icheck, dcheck, ncheck

def test_icheck_dcheck_ncheck(pl500, tmp_path):
    large(tmp_path / "img")
    status, out = pl500.run("icheck", tmp_path, ["/w/img"])
    assert status == 0 and re.search(r"missing +0\n", out) and "bad" not in out and "dup" not in out, out
    with FileSystem.open(str(tmp_path / "img")) as fs:
        d = fs.df()
        want = sorted(ip.number for _, ip in fs.walk("/"))
        names = {p for p, _ in fs.walk("/")}
    assert re.search(r"free +%d\n" % d["free"], out), out
    status, out = pl500.run("dcheck", tmp_path, ["/w/img"])
    assert status == 0 and out.strip() == "/w/img:", out                # no entry out of range
    status, out = pl500.run("ncheck", tmp_path, ["/w/img"])
    assert status == 0, out
    lines = [l.split(None, 1) for l in out.splitlines()[1:]]
    assert sorted(int(i) for i, _ in lines) == want
    assert {re.sub(r"/\.$", "", n.strip()) for _, n in lines} == names


def test_dcheck_and_icheck_find_damage(pl500, base, tmp_path):
    fs211util.damage(base, tmp_path / "bad", "unallocated_entry")
    with open(str(tmp_path / "bad"), "r+b") as f:       # an entry beyond the i-list
        fs = FileSystem(f, writable=True)
        r = fs211util.Raw(fs)
        r.u16(*r.entry("/", "empty"), 30000)
        fs._commit()
    status, out = pl500.run("dcheck", tmp_path, ["/w/bad"])
    assert "30000 bad; 2/empty" in out, out
    # dcheck of PL500 calls pass1 in both loops and never pass2: a wrong link count goes unreported
    fs211util.damage(base, tmp_path / "bad", "link_count")
    status, out = pl500.run("dcheck", tmp_path, ["/w/bad"])
    assert out.strip() == "/w/bad:", out
    fs211util.damage(base, tmp_path / "bad", "missing_block")
    status, out = pl500.run("icheck", tmp_path, ["/w/bad"])
    assert re.search(r"missing +1\n", out), out
