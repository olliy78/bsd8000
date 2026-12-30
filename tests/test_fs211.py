"""tools/fs211.py on the host (plan M3.1): inodes, directories, block mapping, free lists, errors, manifests, the
command, damaged images and random file trees."""
import os
import random
import re
import struct
import subprocess
import sys

import pytest

import env
import fs211
import fs211util
from fs211 import BSIZE, IFDIR, IFREG, FileSystem

TOOL = os.path.join(env.ROOT, "tools", "fs211.py")


@pytest.fixture
def fs(tmp_path):
    with FileSystem.mkfs(str(tmp_path / "img"), 2000) as f:
        yield f


def clean(fs):
    assert fs.check() == []


def lengths(fs, path):
    """[(offset, ino != 0, reclen, name)] of the records of a directory"""
    return [(e.offset, bool(e.ino), e.reclen, e.name.decode()) for e in fs.entries(fs.stat(path))]


def cli(*args, **kw):
    return subprocess.run([sys.executable, "-I", TOOL] + [str(a) for a in args], capture_output=True, **kw)


# ------------------------------------------------------------------------------------------------------- layout

def test_super_block_and_inode_bytes(tmp_path):
    path = tmp_path / "img"
    with FileSystem.mkfs(str(path), 2000, when=0x01020304) as fs:
        fs.create("/f", b"x", mode=0o4755, uid=0x1234, gid=0x5678)
        number = fs.namei("/f")
    data = path.read_bytes()
    assert len(data) == 2000 * BSIZE
    assert struct.unpack_from(">HIh", data, BSIZE) == (33, 2000, fs.sb.nfree)
    assert data[BSIZE + 414:BSIZE + 418] == bytes([1, 2, 3, 4])
    assert data[BSIZE + 446:2 * BSIZE] == bytes(BSIZE - 446)
    at = 2 * BSIZE + (number - 1) * 64
    mode, nlink, uid, gid, size = struct.unpack_from(">HHHHI", data, at)
    assert (mode, nlink, uid, gid, size) == (IFREG | 0o4755, 1, 0x1234, 0x5678, 1)
    assert struct.unpack_from(">III", data, at + 52) == (0x01020304,) * 3


def test_pdp_byte_order(tmp_path):
    """32 bit values: high word first, each word little-endian"""
    path = tmp_path / "img"
    with FileSystem.mkfs(str(path), 2000, pdp=True, when=0x01020304) as fs:
        fs.create("/f", bytes(range(256)) * 40)
        fs.mknod("/tty", "c", 1, 2)
        before = fs211util.tree(fs)
    data = path.read_bytes()
    assert data[BSIZE:BSIZE + 6] == bytes([33, 0, 0, 0, 0xd0, 7])          # isize, fsize = 2000
    assert data[BSIZE + 414:BSIZE + 418] == bytes([2, 1, 4, 3])
    with FileSystem.open(str(path), pdp=True) as fs:
        clean(fs)
        assert fs211util.tree(fs) == before
        assert fs.rdev(fs.stat("/tty")) == (1, 2)
    with pytest.raises(fs211.Damaged, match="SIZE CHECK"):
        FileSystem.open(str(path))
    assert cli("check", "--pdp", path).returncode == 0
    r = cli("check", path)
    assert r.returncode == 1 and b"SIZE CHECK" in r.stdout
    r = cli("put", "--pdp", path, TOOL, "/x")
    assert r.returncode == 2 and b"--pdp is for reading" in r.stderr


# --------------------------------------------------------------------------------------------------------- mkfs

def test_new_file_system(fs):
    clean(fs)
    assert (fs.sb.isize, fs.ninodes, fs.sb.tinode, fs.sb.step, fs.sb.cyl, fs.sb.flags) == (33, 496, 493, 2, 100, 0)
    assert [(n, i) for n, i in fs.iterate("/")] == [(".", 2), ("..", 2), ("lost+found", 3)]
    assert lengths(fs, "/") == [(0, True, 8, "."), (8, True, 12, ".."), (20, True, 492, "lost+found")]
    assert lengths(fs, "/lost+found") == [(0, True, 8, "."), (8, True, 504, ".."), (512, False, 512, "")]
    assert (fs.stat("/").nlink, fs.stat("/").size, fs.stat("/lost+found").size) == (3, 512, 1024)
    assert fs.df()["free"] == 2000 - 33 - 2


@pytest.mark.parametrize("kw,isize,step,cyl", [
    (dict(bytes_per_inode=1024), 127, 2, 100), (dict(bytes_per_inode=65535), 3, 2, 100),
    (dict(gap=5, modulus=7), 33, 5, 7), (dict(gap=0, modulus=0), 33, 3, 750), (dict(gap=9, modulus=4), 33, 3, 4),
])
def test_mkfs_parameters(tmp_path, kw, isize, step, cyl):
    with FileSystem.mkfs(str(tmp_path / "img"), 2000, **kw) as fs:
        clean(fs)
        assert (fs.sb.isize, fs.sb.step, fs.sb.cyl) == (isize, step, cyl)


def test_mkfs_refuses(tmp_path):
    with pytest.raises(fs211.Invalid, match="bad ratio"):
        FileSystem.mkfs(str(tmp_path / "img"), 3)
    with pytest.raises(fs211.Invalid):
        FileSystem.mkfs(str(tmp_path / "img"), 0)


def test_the_same_input_gives_the_same_bytes(tmp_path):
    fs211util.build(tmp_path / "a")
    fs211util.build(tmp_path / "b")
    assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes()


def test_file_system_at_an_offset(tmp_path):
    path = tmp_path / "disk"
    path.write_bytes(b"\xaa" * (3000 * BSIZE))
    with FileSystem.mkfs(str(path), 1000, offset=1000 * BSIZE, size=1000 * BSIZE) as fs:
        fs.create("/f", b"here")
        clean(fs)
    data = path.read_bytes()
    assert len(data) == 3000 * BSIZE
    assert data[:1001 * BSIZE] == b"\xaa" * (1001 * BSIZE)     # in front and the boot block of the partition
    assert data[2000 * BSIZE:] == b"\xaa" * (1000 * BSIZE)
    r = cli("cat", "--offset", "1000K", "--size", "1000K", path, "/f")
    assert (r.returncode, r.stdout) == (0, b"here")
    assert cli("check", "--offset", "1000K", path).returncode == 0
    r = cli("check", "--offset", "1000K", "--size", "999K", path)
    assert r.returncode == 1 and b"larger than the image area" in r.stdout
    with pytest.raises(fs211.Invalid, match="do not fit"):
        FileSystem.mkfs(str(path), 1000, offset=BSIZE, size=999 * BSIZE)


# --------------------------------------------------------------------------------------------------- directories

def test_record_lengths_and_removal(fs):
    fs.mkdir("/d")
    for name in ("a", "bb", "ccccc"):
        fs.create("/d/" + name)
    assert lengths(fs, "/d") == [(0, True, 8, "."), (8, True, 12, ".."), (20, True, 8, "a"), (28, True, 12, "bb"),
                                 (40, True, 472, "ccccc")]
    fs.unlink("/d/bb")            # the room goes to the record before
    assert lengths(fs, "/d") == [(0, True, 8, "."), (8, True, 12, ".."), (20, True, 20, "a"), (40, True, 472, "ccccc")]
    fs.create("/d/x")             # and is used again
    assert lengths(fs, "/d")[2:4] == [(20, True, 8, "a"), (28, True, 12, "x")]
    clean(fs)


def test_names_of_63_bytes_and_chunks(fs):
    fs.mkdir("/d")
    names = ["%02d" % i + "n" * 61 for i in range(20)]     # DIRSIZ 72: seven fit into a chunk
    for n in names:
        fs.create("/d/" + n)
    records = lengths(fs, "/d")
    assert [r[0] for r in records if r[0] % 512 == 0] == [0, 512, 1024]
    assert all(r[0] // 512 == (r[0] + r[2] - 1) // 512 for r in records)
    assert fs.stat("/d").size == 3 * 512
    assert fs.listdir("/d") == names
    clean(fs)
    # the first record of a chunk cannot merge: it stays with inode 0
    first = next(r[3] for r in records if r[0] == 512)
    fs.unlink("/d/" + first)
    assert (512, False, 72, first) in lengths(fs, "/d")
    fs.create("/d/" + first)
    assert (512, True, 72, first) in lengths(fs, "/d")
    clean(fs)
    with pytest.raises(fs211.Invalid):
        fs.create("/d/" + "n" * 64)
    with pytest.raises(fs211.Invalid):
        fs.create("/d/\u00e4")


def test_compaction_and_cut_of_trailing_chunks(fs):
    fs.mkdir("/d")
    names = ["f%02d" % i for i in range(41)]        # DIRSIZ 12: 41 and "." ".." fill 512 bytes
    for n in names:
        fs.create("/d/" + n)
    assert fs.stat("/d").size == 512
    for n in ("f01", "f05", "f09"):
        fs.unlink("/d/" + n)
    fs.create("/d/" + "g" * 20)      # DIRSIZ 28: fits only when the three holes are brought together
    assert fs.stat("/d").size == 512
    clean(fs)
    fs.create("/d/" + "h" * 40)      # a second chunk
    assert fs.stat("/d").size == 1024
    fs.unlink("/d/" + "h" * 40)
    assert fs.stat("/d").size == 1024           # removal leaves the chunk
    fs.unlink("/d/f20")
    fs.create("/d/zz")                          # the next creation cuts it off, as direnter does
    assert fs.stat("/d").size == 512
    clean(fs)


def test_directory_beyond_the_direct_blocks(fs):
    fs.mkdir("/d")
    names = ["%03d" % i + "n" * 60 for i in range(100)]
    for n in names:
        fs.create("/d/" + n)
    assert fs.stat("/d").addr[4] != 0
    assert fs.listdir("/d") == names
    clean(fs)


def test_links_and_rename(fs):
    fs.mkdir("/a")
    fs.mkdir("/b")
    fs.mkdir("/a/sub")
    fs.create("/a/f", b"f")
    fs.link("/a/f", "/b/g")
    assert fs.namei("/a/f") == fs.namei("/b/g") and fs.stat("/b/g").nlink == 2
    assert (fs.stat("/a").nlink, fs.stat("/b").nlink) == (3, 2)
    fs.rename("/a/sub", "/b/moved")
    assert (fs.stat("/a").nlink, fs.stat("/b").nlink) == (2, 3)
    assert fs.namei("/b/moved/..") == fs.namei("/b")
    with pytest.raises(fs211.Invalid, match="into itself"):
        fs.rename("/b", "/b/moved/b")
    fs.create("/a/other", b"other")
    fs.rename("/a/other", "/b/g")          # replaces the second name of f
    assert fs.read("/b/g") == b"other" and fs.stat("/a/f").nlink == 1
    fs.rename("/b/g", "/b/g")
    assert fs.read("/b/g") == b"other"
    with pytest.raises(fs211.IsDirectory):
        fs.link("/a", "/c")
    with pytest.raises(fs211.NotEmpty):
        fs.rmdir("/b")
    with pytest.raises(fs211.IsDirectory):
        fs.unlink("/b")
    with pytest.raises(fs211.Exists):
        fs.create("/b/g")
    fs.remove_tree("/b")
    clean(fs)
    assert fs.listdir("/") == ["lost+found", "a"] and fs.stat("/").nlink == 4


def test_rename_onto_a_directory(fs):
    for p in ("/a", "/a/x", "/b", "/b/y", "/b/y/full"):
        fs.mkdir(p)
    with pytest.raises(fs211.NotEmpty):
        fs.rename("/a/x", "/b/y")
    clean(fs)
    number = fs.namei("/a/x")
    fs.rmdir("/b/y/full")
    fs.rename("/a/x", "/b/y")
    assert fs.namei("/b/y") == number and fs.namei("/b/y/..") == fs.namei("/b")
    assert (fs.stat("/a").nlink, fs.stat("/b").nlink) == (2, 3)
    fs.mkdir("/b/z")
    fs.rename("/b/z", "/b/y")                   # within one directory
    assert fs.stat("/b").nlink == 3 and fs.listdir("/b") == ["y"]
    clean(fs)


def test_a_refused_replacement_keeps_the_old_contents(tmp_path):
    with FileSystem.mkfs(str(tmp_path / "img"), 100) as fs:
        fs.create("/a", b"old")
        assert_unchanged(tmp_path / "img", (tmp_path / "img").read_bytes(),
                         lambda: fs.replace("/a", bytes(200 * BSIZE)), fs211.NoSpace)
        assert fs.read("/a") == b"old"


def hostile_image(img, name):
    """/d/file renamed below the file system to `name`, which no system call could do; /x exists"""
    with FileSystem.mkfs(str(img), 200) as fs:
        fs.create("/x", b"gotcha")
        fs.mkdir("/d")
        fs.create("/d/link")
        fs.create("/d/file")
    with open(str(img), "r+b") as f:
        fs = FileSystem(f, writable=True)
        r = fs211util.Raw(fs)
        bno, off = r.entry("/d", "file")
        r.u16(bno, off + 4, len(name))
        r.poke(bno, off + 6, name + b"\0")
        fs._commit()


@pytest.mark.parametrize("name", [b"../x", b"link"])
def test_get_refuses_impossible_names(tmp_path, name):
    """a name with a slash would lead out of the target directory; one name twice"""
    hostile_image(tmp_path / "img", name)
    (tmp_path / "out").mkdir()
    res = cli("get", tmp_path / "img", "/d", tmp_path / "out" / "d")
    assert res.returncode == 2 and b"impossible file name" in res.stderr, res.stderr
    assert not (tmp_path / "out" / "x").exists()


def test_symbolic_links(fs):
    fs.mkdir("/d")
    fs.create("/d/f", b"data")
    fs.symlink("d", "/s")
    fs.symlink("/s/f", "/d/abs")
    fs.symlink("loop", "/loop")
    assert fs.read("/s/abs") == b"data" and fs.readlink("/s/abs") == "/s/f"
    assert fs.stat("/s").type == fs211.IFLNK and fs.stat("/s", follow=True).type == IFDIR
    with pytest.raises(fs211.Invalid, match="too many symbolic links"):
        fs.namei("/loop")
    fs.unlink("/s")
    assert fs.exists("/d/f")
    clean(fs)


def test_attributes(fs):
    fs.mkdir("/d")
    fs.chown("/d", 5, 7)
    fs.create("/d/f")
    assert (fs.stat("/d/f").uid, fs.stat("/d/f").gid) == (0, 7)       # the group of the directory
    fs.chmod("/d/f", 0o4711)
    fs.chflags("/d/f", 0x0201)
    fs.utime("/d/f", 100, 200)
    ip = fs.stat("/d/f")
    assert (ip.mode, ip.flags, ip.atime, ip.mtime, ip.ctime) == (IFREG | 0o4711, 0x0201, 100, 200, fs211.DEFAULT_TIME)
    with pytest.raises(fs211.Invalid):
        fs.utime("/d/f", -1)
    with pytest.raises(fs211.Invalid):
        fs.chown("/d/f", 70000)
    clean(fs)


# ---------------------------------------------------------------------------------------------------------- bmap

SINGLE = 4
DOUBLE = SINGLE + 256
TRIPLE = DOUBLE + 256 * 256


@pytest.mark.parametrize("block,level", [(0, 0), (3, 0), (SINGLE, 1), (DOUBLE - 1, 1), (DOUBLE, 2), (TRIPLE - 1, 2),
                                         (TRIPLE, 3), (TRIPLE + 256 * 256 + 256 + 1, 3)])
def test_sparse_file_at_each_level(fs, block, level):
    free = fs.df()["free"]
    fs.create("/s")
    fs.write("/s", b"Z" * 10, block * BSIZE + 5)
    ip = fs.stat("/s")
    assert ip.size == block * BSIZE + 15
    assert [i for i, a in enumerate(ip.addr) if a] == [block if level == 0 else 3 + level]
    assert free - fs.df()["free"] == level + 1
    assert fs.read("/s", block * BSIZE, 100) == bytes(5) + b"Z" * 10
    assert fs.read("/s", 0, 8) == (bytes(5) + b"ZZZ" if block == 0 else bytes(8))
    clean(fs)
    fs.unlink("/s")
    assert fs.df()["free"] == free
    clean(fs)


def test_triple_indirect_index(fs):
    """the entry of each indirect block: 8 bits of the block number for each level"""
    fs.create("/s")
    fs.write("/s", b"q", (TRIPLE + (3 << 16) + (2 << 8) + 1) * BSIZE)
    bno = fs.stat("/s").addr[6]
    for index in (3, 2, 1):
        words = struct.unpack(">256I", bytes(fs._block(bno)))
        assert [i for i, w in enumerate(words) if w] == [index]
        bno = words[index]
    with pytest.raises(fs211.Invalid, match="too large"):
        fs.write("/s", b"q", fs211.MAXSIZE)


def test_truncate(fs):
    free = fs.df()["free"]
    data = random.Random(1).randbytes(300 * BSIZE + 17)
    fs.create("/f", data)
    fs.write("/f", b"far", (TRIPLE + 70000) * BSIZE)
    fs.truncate("/f", len(data))
    clean(fs)
    assert fs.read("/f") == data
    for length in (270 * BSIZE, DOUBLE * BSIZE, 259 * BSIZE + 1, SINGLE * BSIZE + 1, SINGLE * BSIZE, 100, 0):
        fs.truncate("/f", length)
        clean(fs)
        assert fs.read("/f") == data[:length]
    assert fs.df()["free"] == free and fs.stat("/f").addr == [0] * 7
    fs.truncate("/f", 3000)          # growing allocates the block of the last byte only, as itrunc does
    assert fs.read("/f") == bytes(3000) and free - fs.df()["free"] == 1
    fs.create("/g", b"x" * 100)
    fs.truncate("/g", 10)
    fs.truncate("/g", 100)
    assert fs.read("/g") == b"x" * 10 + bytes(90)
    clean(fs)


# ----------------------------------------------------------------------------------------------------- free list

def chain(fs):
    """-> [(block of the chain, its nfree, its entries)] from the super block on"""
    out, link = [], fs.sb.free[0]
    while link:
        words = struct.unpack(">h50I", bytes(fs._block(link))[:202])
        out.append((link, words[0], words[1:]))
        link = words[1]
    return out


def test_free_list_blocks(fs):
    blocks = chain(fs)
    assert len(blocks) == (2000 - 33) // 50
    assert all(n == 50 for _, n, _ in blocks)
    assert blocks[-1][2][0] == 0                        # the list ends with block number 0
    free = fs.free_list()
    assert len(free) == fs.sb.tfree == len(set(free))
    assert [b - free[0] for b in free[:4]] == [0, 2, 4, 6]        # -m 2


def test_blocks_are_allocated_in_the_order_of_the_list(fs):
    want = fs.free_list()[:200]
    fs.create("/f", bytes(4 * BSIZE))
    assert fs.stat("/f").addr[:4] == want[:4]
    fs.write("/f", bytes(120 * BSIZE), 4 * BSIZE)
    ip = fs.stat("/f")
    assert ip.addr[4] == want[4]                        # the indirect block before its first data block
    assert [fs.bmap(ip, n) for n in range(4, 124)] == want[5:125]


def test_free_and_allocate_again(fs):
    before = fs.free_list()
    fs.create("/f", bytes(130 * BSIZE))
    taken = before[:131]
    assert fs.free_list() == before[131:]
    fs.truncate("/f", 0)
    after = fs.free_list()
    assert sorted(after) == sorted(before)
    # itrunc: the indirect tree first, from its end, then the direct blocks from the last one
    order = taken[5:][::-1] + [taken[4]] + taken[:4][::-1]
    assert after[:131] == order[::-1]
    assert all(n == 50 for _, n, _ in chain(fs))
    clean(fs)


# -------------------------------------------------------------------------------------------- full file system

def assert_unchanged(path, before, call, error):
    with pytest.raises(error):
        call()
    assert path.read_bytes() == before, "the refused call changed the image"
    with FileSystem.open(str(path)) as f:
        assert f.check() == []


def full_disk(path):
    """fill a file system until no block is left; each refused call must leave the image as it was"""
    with FileSystem.mkfs(str(path), 100, bytes_per_inode=1024) as fs:
        fs.create("/a", bytes(10 * BSIZE))
        free = fs.df()["free"]
        assert_unchanged(path, path.read_bytes(), lambda: fs.create("/b", bytes(free * BSIZE)), fs211.NoSpace)
        assert fs.df()["free"] == free and not fs.exists("/b")
        fs.create("/b", bytes((free - 1) * BSIZE))              # one block for the indirect block
        assert fs.df()["free"] == 0
        assert_unchanged(path, path.read_bytes(), lambda: fs.write("/a", b"x", 20 * BSIZE), fs211.NoSpace)
        assert_unchanged(path, path.read_bytes(), lambda: fs.mkdir("/d"), fs211.NoSpace)
        fs.create("/c")                                         # an empty file needs no block
        fs.unlink("/b")
        assert fs.df()["free"] == free
        clean(fs)


def out_of_inodes(path):
    with FileSystem.mkfs(str(path), 100, bytes_per_inode=65535) as fs:
        assert fs.ninodes == 16
        for i in range(12):                                     # 4 .. 15: 16 is never used
            fs.create("/f%d" % i)
        assert fs.df()["ifree"] == 1
        assert_unchanged(path, path.read_bytes(), lambda: fs.create("/g"), fs211.NoInodes)
        assert_unchanged(path, path.read_bytes(), lambda: fs.mkdir("/g"), fs211.NoInodes)
        fs.unlink("/f3")
        fs.create("/g")
        clean(fs)


def test_full_disk(tmp_path):
    full_disk(tmp_path / "img")


def test_out_of_inodes(tmp_path):
    out_of_inodes(tmp_path / "img")


def test_a_read_only_file_system_is_not_written(tmp_path):
    fs211util.build(tmp_path / "img")
    with FileSystem.open(str(tmp_path / "img")) as fs:
        with pytest.raises(fs211.FsError, match="reading only"):
            fs.create("/x")


# ----------------------------------------------------------------------------------------------- damaged images

@pytest.fixture(scope="module")
def base(tmp_path_factory):
    path = tmp_path_factory.mktemp("fs211") / "base"
    fs211util.build(path)
    with FileSystem.open(str(path)) as fs:
        assert fs.check() == []
    return path


@pytest.mark.parametrize("name", sorted(fs211util.DAMAGES))
def test_damage_is_found(base, tmp_path, name):
    fs211util.damage(base, tmp_path / "bad", name)
    before = (tmp_path / "bad").read_bytes()
    r = cli("check", tmp_path / "bad")
    out = r.stdout.decode()
    assert r.returncode == 1, out + r.stderr.decode()
    assert any(re.search(fs211util.DAMAGES[name][1], line) for line in out.splitlines()), out
    assert (tmp_path / "bad").read_bytes() == before


def test_one_lost_tree_is_reported_once(base, tmp_path):
    fs211util.damage(base, tmp_path / "bad", "unref_file")
    with open(str(tmp_path / "bad"), "r+b") as f:
        fs = FileSystem(f, writable=True)
        r = fs211util.Raw(fs)
        r.u16(*r.entry("/", "dir"), 0)          # /dir with /dir/sub below
        r.inode(fs211.ROOTINO, nlink=3)
        fs._commit()
        messages = fs.check()
    assert [m for m in messages if m.startswith("UNREF DIR")] == ["UNREF DIR I=4"], messages


def test_exit_status_of_check(tmp_path):
    fs211util.build(tmp_path / "img")
    r = cli("check", tmp_path / "img")
    assert (r.returncode, r.stdout) == (0, b"")
    assert cli("check", tmp_path / "none").returncode == 2
    (tmp_path / "junk").write_bytes(b"\x00\x05" + b"junk" * 1000)
    assert cli("check", tmp_path / "junk").returncode == 1


def test_check_survives_random_damage(base, tmp_path):
    """any byte of the used part overwritten: a report or nothing, never an exception"""
    rng = random.Random(7)
    good = base.read_bytes()
    found = 0
    for turn in range(300):
        data = bytearray(good)
        for _ in range(rng.randint(1, 8)):
            at = rng.choice((rng.randrange(BSIZE, BSIZE + 446), rng.randrange(2 * BSIZE, 60 * BSIZE),
                             rng.randrange(BSIZE, len(good))))
            data[at:at + 2] = rng.choice((b"\xff\xff", b"\0\0", rng.randbytes(2), b"\0\x02"))
        (tmp_path / "bad").write_bytes(data[:len(good)])
        with open(str(tmp_path / "bad"), "rb") as f:
            found += bool(FileSystem(f).check())
    assert found > 100


# -------------------------------------------------------------------------------------------- random file trees

class Node:
    def __init__(self, kind, data=b"", children=None):
        self.kind, self.data = kind, bytearray(data)
        self.children = {} if kind == "d" else None


def walk(node, path=""):
    for name, child in node.children.items():
        yield path + "/" + name, child, node, name
        if child.kind == "d":
            yield from walk(child, path + "/" + name)


class Model:
    """the same operations on a tree in memory"""

    def __init__(self, fs, rng):
        self.fs, self.rng = fs, rng
        self.root = Node("d")
        self.root.children["lost+found"] = Node("d")
        self.serial = 0

    def name(self):
        self.serial += 1
        return ("%d-" % self.serial) + "n" * self.rng.choice((0, 1, 3, 10, 58))

    def pick(self, kinds, empty=False):
        found = [w for w in walk(self.root) if w[1].kind in kinds and w[0] != "/lost+found"
                 and not (empty and w[1].children)]
        return self.rng.choice(found) if found else None

    def directory(self):
        dirs = [("", self.root)] + [(p, n) for p, n, _, _ in walk(self.root) if n.kind == "d"]
        return self.rng.choice(dirs)

    def data(self):
        return self.rng.randbytes(self.rng.choice((0, 1, 100, 1023, 1024, 1025, 4096, 5000, 30000)))

    def create(self):
        path, parent = self.directory()
        name, kind = self.name(), self.rng.choice("---dl")
        full = path + "/" + name
        if kind == "-":
            node = Node("-", self.data())
            self.fs.create(full, bytes(node.data))
        elif kind == "d":
            node = Node("d")
            self.fs.mkdir(full)
        else:
            node = Node("l", b"/x" * self.rng.randrange(1, 100))
            self.fs.symlink(node.data.decode(), full)
        parent.children[name] = node

    def write(self):
        found = self.pick("-")
        if found:
            path, node = found[:2]
            data = self.data()
            at = self.rng.choice((0, len(node.data), self.rng.randrange(0, 400000)))
            self.fs.write(path, data, at)
            if data:
                node.data.extend(bytes(max(0, at - len(node.data))))
                node.data[at:at + len(data)] = data

    def truncate(self):
        found = self.pick("-")
        if found:
            path, node = found[:2]
            length = self.rng.randrange(0, len(node.data) + 3000)
            self.fs.truncate(path, length)
            node.data = node.data[:length] + bytearray(max(0, length - len(node.data)))

    def delete(self):
        found = self.pick("-l") if self.rng.random() < 0.8 else self.pick("d", empty=True)
        if found:
            path, node, parent, name = found
            (self.fs.rmdir if node.kind == "d" else self.fs.unlink)(path)
            del parent.children[name]

    def link(self):
        found = self.pick("-l")
        if found:
            path, parent = self.directory()
            name = self.name()
            self.fs.link(found[0], path + "/" + name)
            parent.children[name] = found[1]

    def rename(self):
        found = self.pick("-ld")
        if not found:
            return
        old, node, parent, name = found
        path, target = self.directory()
        if node.kind == "d" and (path + "/").startswith(old + "/"):
            return
        new, victim = self.name(), None
        if node.kind != "d" and self.rng.random() < 0.3:
            names = [n for n, c in target.children.items() if c.kind != "d"]
            if names:
                new = victim = self.rng.choice(names)
        self.fs.rename(old, path + "/" + new)
        if victim is not None and target.children[victim] is node:
            return
        del parent.children[name]
        target.children[new] = node

    def compare(self):
        """the file system holds exactly the model, and `check` finds nothing"""
        assert self.fs.check() == []
        want, links, inodes = {}, {}, {}
        for path, node, _, _ in walk(self.root):
            want[path] = node
            links[id(node)] = links.get(id(node), 0) + 1
        got = dict(self.fs.walk("/"))
        assert sorted(got) == sorted(want)
        for path, node in want.items():
            ip = got[path]
            assert fs211.TYPES[ip.type] == node.kind, path
            assert inodes.setdefault(id(node), ip.number) == ip.number, path
            if node.kind == "d":
                assert ip.nlink == 2 + sum(c.kind == "d" for c in node.children.values()), path
            else:
                assert ip.nlink == links[id(node)], path
                assert ip.size == len(node.data), path
                assert self.fs._read(ip, 0, ip.size) == bytes(node.data), path


def random_tree(path, seed, phases=8, steps=60):
    """-> the model after `phases` rounds of operations, each compared and checked"""
    with FileSystem.mkfs(str(path), 8000, bytes_per_inode=4096) as fs:
        model = Model(fs, random.Random(seed))
        for phase in range(phases):
            weights = (8, 3, 1, 2, 1, 2) if phase % 3 != 2 else (1, 1, 2, 8, 1, 2)
            operations = (model.create, model.write, model.truncate, model.delete, model.link, model.rename)
            for _ in range(steps):
                model.rng.choices(operations, weights)[0]()
            model.compare()
    return model


@pytest.mark.parametrize("seed", range(4))
def test_random_trees(tmp_path, seed):
    model = random_tree(tmp_path / "img", seed)
    with FileSystem.open(str(tmp_path / "img"), writable=True) as fs:    # once more from the file
        model.fs = fs
        model.compare()
        for name in fs.listdir("/"):
            fs.remove_tree("/" + name)
        clean(fs)
        d = fs.df()
        assert d["used"] == 1 and d["iused"] == 2            # the root and inode 1


# -------------------------------------------------------------------------------------- manifests and host trees

MANIFEST = """\
# type path keys
d /bin mode=755 time=1987-01-02
d /dev uid=1 gid=2
f /bin/sh mode=4555 source=src/sh time=600000000
l /bin/rsh target=/bin/sh
c /dev/console major=0 minor=0 mode=622
b /dev/ra0 major=4 minor=8
s /sh target=bin/sh
d /lost+found mode=700
f "/bin/two words" source="src/two words" flags=0x1
"""


def manifest_tree(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "sh").write_bytes(b"#!shell\n" * 500)
    (tmp_path / "src" / "two words").write_bytes(b"w")
    (tmp_path / "m").write_text(MANIFEST)
    return tmp_path / "m"


def test_manifest(tmp_path):
    manifest = manifest_tree(tmp_path)
    for name in ("a", "b"):
        assert cli("mkfs", tmp_path / name, 500).returncode == 0
        r = cli("putdir", "--manifest", tmp_path / name, manifest)
        assert r.returncode == 0, r.stderr
    assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes()
    with FileSystem.open(str(tmp_path / "a")) as fs:
        clean(fs)
        t = fs211util.tree(fs)
        assert t["/bin/sh"][:5] == ("-", 0o4555, 0, 0, 2) and t["/bin/rsh"] == t["/bin/sh"]
        assert t["/bin/sh"][5] == b"#!shell\n" * 500
        assert t["/dev"][:4] == ("d", 0o755, 1, 2)
        assert t["/dev/console"] == ("c", 0o622, 0, 0, 1, (0, 0)) and t["/dev/ra0"][5] == (4, 8)
        assert t["/sh"] == ("l", 0o777, 0, 0, 1, "bin/sh") and t["/lost+found"][1] == 0o700
        assert t["/bin/two words"][5] == b"w" and fs.stat("/bin/two words").flags == 1
        sh, bin_ = fs.stat("/bin/sh"), fs.stat("/bin")
        assert (sh.atime, sh.mtime) == (600000000, 600000000)
        assert bin_.mtime == 536544000 and fs.stat("/dev").mtime == fs211.DEFAULT_TIME


@pytest.mark.parametrize("line,message", [
    ("x /a", "unknown type"), ("f /a", "needs source"), ("f a source=m", "not absolute"), ("d /a size=1", "unknown key"),
    ("c /a major=1", "needs major and minor"), ("d /a mode=9", "invalid literal"), ("d /a time=never", "bad time"),
    ("d /no/such", "no such file"), ("f /a source=missing", "No such file"),
])
def test_manifest_errors_name_the_line(tmp_path, line, message):
    (tmp_path / "m").write_text("# first\n" + line + "\n")
    cli("mkfs", tmp_path / "img", 200)
    r = cli("putdir", "--manifest", tmp_path / "img", tmp_path / "m")
    assert r.returncode == 2 and ("m:2:" in r.stderr.decode()) and message in r.stderr.decode(), r.stderr


def test_host_tree_round_trip(tmp_path):
    src = tmp_path / "src"
    (src / "a" / "b").mkdir(parents=True)
    (src / "a" / "f").write_bytes(random.Random(3).randbytes(70000))
    (src / "a" / "b" / "g").write_bytes(b"")
    os.link(src / "a" / "f", src / "a" / "b" / "hard")
    os.symlink("f", src / "a" / "soft")
    os.chmod(src / "a" / "f", 0o751)
    assert cli("mkfs", tmp_path / "img", 500).returncode == 0
    r = cli("putdir", tmp_path / "img", src)
    assert r.returncode == 0, r.stderr
    with FileSystem.open(str(tmp_path / "img")) as fs:
        clean(fs)
        assert fs.namei("/a/f") == fs.namei("/a/b/hard")
        assert fs.stat("/a/f").mode == IFREG | 0o751
    r = cli("get", tmp_path / "img", "/a", tmp_path / "out")
    assert r.returncode == 0, r.stderr
    out = tmp_path / "out"
    assert (out / "f").read_bytes() == (src / "a" / "f").read_bytes() == (out / "b" / "hard").read_bytes()
    assert os.readlink(out / "soft") == "f" and (out / "b" / "g").read_bytes() == b""


def test_command(tmp_path):
    img, host = tmp_path / "img", tmp_path / "host"
    host.write_bytes(b"text\n")

    def ok(*args):
        r = cli(*args)
        assert r.returncode == 0, (args, r.stdout, r.stderr)
        return r.stdout.decode()

    assert ok("mkfs", img, 300, "--inodes", 64) == "300 blocks, 64 inodes, 292 blocks free\n"
    assert "1008 inodes" in ok("mkfs", tmp_path / "other", 8192, "--inodes", 1023)
    ok("mkdir", img, "/d")
    ok("put", img, host, "/d")
    ok("put", img, host, "/d/host", "--mode", "600")         # over the existing file
    ok("mknod", img, "/d/tty", "c", 2, 3)
    ok("ln", img, "/d/host", "/h2")
    ok("symlink", img, "/d/host", "/s")
    ok("mv", img, "/h2", "/h3")
    ok("chmod", img, "640", "/h3")
    ok("chown", img, "3:4", "/h3")
    ok("chown", img, ":9", "/h3")
    ok("chflags", img, "0x200", "/h3")
    ok("utime", img, "1987-03-04T05:06", "/h3")
    assert ok("cat", img, "/s") == "text\n"
    assert re.search(r"-rw-r----- +2 +3 +9 +5 1987-03-04 05:06 h3 flags=0x200", ok("ls", img))
    listing = ok("ls", img, "/", "-R")
    assert "/d/tty" in listing and "2, 3" in listing and "/s -> /d/host" in listing
    assert ok("df", img).splitlines()[1] == "inodes 64 used 7 free 57"
    ok("rm", img, "/h3")
    ok("rm", img, "-r", "/d")
    ok("rm", img, "/s")
    assert ok("check", img) == ""
    r = cli("cat", img, "/d/host")
    assert r.returncode == 2 and b"no such file" in r.stderr


# ----------------------------------------------------------------------------------------------- counter-checks
# each breaks one property on purpose and requires the test of that property to fail for that reason

def test_counter_removal_without_merge(tmp_path, monkeypatch):
    def remove(self, dp, name):
        e = self._lookup(dp, name)
        self._write(dp, e.offset, bytes(2))         # d_ino = 0 and nothing else

    monkeypatch.setattr(FileSystem, "_dirremove", remove)
    with FileSystem.mkfs(str(tmp_path / "img"), 2000) as fs:
        with pytest.raises(AssertionError, match=r"At index 2 diff: \(20, True, 8, 'a'\) != \(20, True, 20, 'a'\)"):
            test_record_lengths_and_removal(fs)


def test_counter_free_without_count(tmp_path, monkeypatch):
    real = FileSystem._free

    def free(self, bno):
        real(self, bno)
        self.sb.tfree -= 1

    monkeypatch.setattr(FileSystem, "_free", free)
    with pytest.raises(AssertionError, match="FREE BLK COUNT WRONG"):
        random_tree(tmp_path / "img", 0, phases=3)


def test_counter_writes_without_transaction(tmp_path, monkeypatch):
    """blocks written at once: a refused call leaves a changed image"""
    real = FileSystem._write_block

    def write_through(self, bno, data):
        real(self, bno, data)
        self.f.seek(self.offset + bno * BSIZE)
        self.f.write(data)
        self.f.flush()

    monkeypatch.setattr(FileSystem, "_write_block", write_through)
    with pytest.raises(AssertionError, match="the refused call changed the image"):
        full_disk(tmp_path / "img")


def test_counter_last_inode_used(tmp_path, monkeypatch):
    """an allocator that hands out the last inode, as the kernel would: fsck's rule, and ours, call it damage"""
    real = FileSystem.ninodes
    with FileSystem.mkfs(str(tmp_path / "img"), 100, bytes_per_inode=65535) as fs:
        for i in range(12):
            fs.create("/f%d" % i)
        monkeypatch.setattr(FileSystem, "ninodes", property(lambda s: real.fget(s) + (s._depth > 0)))
        fs.create("/last")
        monkeypatch.setattr(FileSystem, "ninodes", real)
        assert fs.namei("/last") == 16
        assert [m.split(" offset")[0] for m in fs.check()][0] == "DIRECTORY CORRUPTED / I=2"


def test_counter_get_without_the_name_check(tmp_path, monkeypatch):
    """taking the names as they are, `get` writes outside its target directory"""
    hostile_image(tmp_path / "img", b"../x")
    monkeypatch.setattr(FileSystem, "listdir",
                        lambda self, path="/": [n for n, _ in self.iterate(path) if n not in (".", "..")])
    (tmp_path / "out").mkdir()
    with FileSystem.open(str(tmp_path / "img")) as fs:
        fs211.get(fs, "/d", str(tmp_path / "out" / "d"))
    assert (tmp_path / "out" / "x").read_bytes() == b"gotcha"


@pytest.mark.parametrize("phase,damage", [("free_blocks", "missing_block"), ("links", "link_count"),
                                          ("free_inodes", "free_inode_count"), ("blocks", "dup_block")])
def test_counter_check_without_a_phase(base, tmp_path, monkeypatch, phase, damage):
    """the damage is reported by the phase it belongs to and by nothing else by chance"""
    fs211util.damage(base, tmp_path / "bad", damage)

    def messages():
        with open(str(tmp_path / "bad"), "rb") as f:
            return FileSystem(f).check()

    pattern = fs211util.DAMAGES[damage][1]
    assert any(re.search(pattern, m) for m in messages())
    if phase != "blocks":
        monkeypatch.setattr(fs211.Checker, phase, lambda self: None)
    else:
        real = fs211.Checker.block

        def block(self, ino, bno, level, start, used):
            self.owner.pop(bno, None)
            real(self, ino, bno, level, start, used)

        monkeypatch.setattr(fs211.Checker, "block", block)
    assert not any(re.search(pattern, m) for m in messages()), messages()
