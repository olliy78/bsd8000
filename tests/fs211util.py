"""Shared by the tests of tools/fs211.py: comparison of a file system with a model, and the list of deliberately
damaged images, each with the message of `check` and of the fsck of PL500."""
import shutil

import fs211

BLOCKS = 600
DATA = bytes(range(256)) * 24          # 6 KB: 4 direct blocks and 2 behind a single indirect block


def build(path, clean=True):
    """the image that the damages start from -> nothing; closed"""
    with fs211.FileSystem.mkfs(str(path), BLOCKS, bytes_per_inode=4096, clean=clean) as fs:
        fs.mkdir("/dir")
        fs.mkdir("/dir/sub")
        fs.create("/file", b"one\n")
        fs.create("/dir/big", DATA)
        fs.create("/dir/sub/small", b"two\n" * 300)
        fs.link("/file", "/dir/again")
        fs.symlink("/dir/big", "/sym")
        fs.mknod("/dev0", "c", 3, 7)
        fs.create("/empty")


class Raw:
    """changes an image below the level of the file system operations"""

    def __init__(self, fs):
        self.fs = fs

    def ino(self, path):
        return self.fs.namei(path, follow=False)

    def inode(self, path_or_number, **fields):
        number = path_or_number if isinstance(path_or_number, int) else self.ino(path_or_number)
        ip = self.fs.iget(number)
        for name, value in fields.items():
            setattr(ip, name, value)
        self.fs.iput(ip)
        return ip

    def addr(self, path, index, value):
        ip = self.fs.iget(self.ino(path))
        ip.addr[index] = value
        self.fs.iput(ip)

    def poke(self, bno, offset, data):
        buf = self.fs._block(bno)
        buf[offset:offset + len(data)] = data
        self.fs._write_block(bno, buf)

    def u16(self, bno, offset, value):
        self.poke(bno, offset, value.to_bytes(2, "big"))

    def u32(self, bno, offset, value):
        self.poke(bno, offset, value.to_bytes(4, "big"))

    def entry(self, directory, name):
        """-> (disk block, byte offset in it) of the record of `name`"""
        dp = self.fs.iget(self.ino(directory))
        for e in self.fs.entries(dp):
            if e.ino and e.name == name.encode():
                return self.fs.bmap(dp, e.offset // 1024), e.offset % 1024
        raise KeyError(name)


def _dup(r):
    r.addr("/file", 0, r.fs.stat("/dir/big").addr[0])


def _indirect_bad(r):
    r.u32(r.fs.stat("/dir/big").addr[4], 4, 7777777)


def _truncated(r):
    # one block and one byte beyond the direct ones: fsck overlooks the first entry behind a size that is an exact
    # multiple of the block size
    r.inode("/dir/big", size=4 * 1024 + 1)


def _beyond(r):
    r.addr("/file", 2, r.fs.free_list()[3])


def _size0(r):
    r.inode("/file", size=0)


def _partial(r):
    r.inode(40, size=10)


def _type(r):
    r.inode("/file", mode=0o010644)


def _links(r):
    r.inode("/dir/big", nlink=3)


def _unref(r):
    bno, off = r.entry("/", "empty")
    r.u16(bno, off, 0)


def _unref_dir(r):
    bno, off = r.entry("/dir", "sub")
    r.u16(bno, off, 0)
    r.inode("/dir", nlink=2)


def _unallocated(r):
    bno, off = r.entry("/", "empty")
    r.u16(bno, off, 50)


def _dot(r):
    r.u16(r.fs.stat("/dir/sub").addr[0], 0, fs211.ROOTINO)


def _nodot(r):
    r.poke(r.fs.stat("/dir/sub").addr[0], 6, b"x")


def _dotdot(r):
    r.u16(r.fs.stat("/dir/sub").addr[0], 8, fs211.ROOTINO)


def _nodotdot(r):
    r.poke(r.fs.stat("/dir/sub").addr[0], 8 + 6, b"xx")


def _extra(r):
    bno, off = r.entry("/dir/sub", "small")
    r.u16(bno, off + 4, 2)
    r.poke(bno, off + 6, b"..\0\0\0\0")


def _hardlink(r):
    bno, off = r.entry("/", "empty")
    r.u16(bno, off, r.ino("/dir/sub"))


def _corrupt(r):
    bno, off = r.entry("/", "file")
    r.u16(bno, off + 2, 6)


def _high_bit(r):
    bno, off = r.entry("/", "file")
    r.poke(bno, off + 6, b"\xe9")


def _zerodir(r):
    r.inode("/lost+found", size=0)


def _dirlength(r):
    r.inode("/dir/sub", size=500)


def _free_bad(r):
    r.fs.sb.free[r.fs.sb.nfree - 1] = 3


def _free_dup(r):
    r.fs.sb.free[r.fs.sb.nfree - 1] = r.fs.sb.free[r.fs.sb.nfree - 2]


def _free_used(r):
    r.fs.sb.free[r.fs.sb.nfree - 1] = r.fs.stat("/dir/big").addr[1]


def _missing(r):
    r.fs.sb.nfree -= 1
    r.fs.sb.tfree -= 1


def _tfree(r):
    r.fs.sb.tfree += 3


def _nfree(r):
    r.fs.sb.nfree = 60


def _tinode(r):
    r.fs.sb.tinode += 1


def _ifree(r):
    r.fs.sb.ninode = 2
    r.fs.sb.inode[0] = 40
    r.fs.sb.inode[1] = r.ino("/file")


def _noroot(r):
    r.inode(fs211.ROOTINO, mode=0, size=0, addr=[0] * 7)


def _fsize(r):
    r.fs.sb.isize = r.fs.sb.fsize + 1


# name -> (damage, regular expression of a line of `check`, text the fsck of PL500 prints or None where it is silent)
DAMAGES = {
    "bad_block": (lambda r: r.addr("/dir/big", 1, 5), r"BAD BLOCK 5 I=\d+", "5 BAD I="),
    "bad_block_indirect": (_indirect_bad, r"BAD BLOCK 7777777 I=", "7777777 BAD I="),
    "dup_block": (_dup, r"DUP BLOCK \d+ I=", " DUP I="),
    "partially_truncated": (_truncated, r"PARTIALLY TRUNCATED INODE", "PARTIALLY TRUNCATED INODE"),
    "block_beyond_size": (_beyond, r"BLOCK BEYOND SIZE I=\d+ di_addr\[2\]", "UNKNOWN FILE TYPE"),
    "size_0_with_blocks": (_size0, r"SIZE=0 FILE HAS ALLOCATED BLOCKS", "SIZE=0 FILE HAS ALLOCATED BLOCKS"),
    "partially_allocated": (_partial, r"PARTIALLY ALLOCATED INODE I=40", "PARTIALLY ALLOCATED INODE I=40"),
    "unknown_type": (_type, r"UNKNOWN FILE TYPE", "UNKNOWN FILE TYPE"),
    "link_count": (_links, r"LINK COUNT I=\d+ COUNT 3 SHOULD BE 1", "LINK COUNT FILE"),
    "unref_file": (_unref, r"UNREF FILE I=", "UNREF FILE"),
    "unref_dir": (_unref_dir, r"UNREF DIR I=", "UNREF DIR"),
    "unallocated_entry": (_unallocated, r"UNALLOCATED I=50 NAME=/empty", "UNALLOCATED"),
    "dot_number": (_dot, r"BAD INODE NUMBER FOR '\.' /dir/sub", "BAD INODE NUMBER FOR '.'"),
    "dot_missing": (_nodot, r"MISSING '\.' /dir/sub", "MISSING '.'"),
    "dotdot_number": (_dotdot, r"BAD INODE NUMBER FOR '\.\.' /dir/sub", "BAD INODE NUMBER FOR '..'"),
    "dotdot_missing": (_nodotdot, r"MISSING '\.\.' /dir/sub", "MISSING '..'"),
    "extra_dotdot": (_extra, r"EXTRA '\.\.' ENTRY /dir/sub", "EXTRA '..' ENTRY"),
    "hard_link_to_directory": (_hardlink, r"EXTRANEOUS HARD LINK TO A DIRECTORY", "EXTRANEOUS HARD LINK TO DIRECTORY"),
    "record_length": (_corrupt, r"DIRECTORY CORRUPTED / I=2", "DIRECTORY CORRUPTED"),
    "name_high_bit": (_high_bit, r"DIRECTORY CORRUPTED / I=2", "DIRECTORY CORRUPTED"),
    "zero_length_directory": (_zerodir, r"ZERO LENGTH DIRECTORY /lost\+found", "ZERO LENGTH DIRECTORY"),
    "directory_length": (_dirlength, r"LENGTH 500 NOT MULTIPLE OF 512", "LENGTH 500 NOT MULTIPLE OF 512"),
    "bad_block_in_free_list": (_free_bad, r"BAD BLOCK 3 IN FREE LIST", "BAD BLKS IN FREE LIST"),
    "dup_block_in_free_list": (_free_dup, r"DUP BLOCK \d+ IN FREE LIST$", "DUP BLKS IN FREE LIST"),
    "used_block_in_free_list": (_free_used, r"DUP BLOCK \d+ IN FREE LIST \(in use by", "DUP BLKS IN FREE LIST"),
    "missing_block": (_missing, r"BLK\(S\) MISSING: 1$", "BLK(S) MISSING"),
    "free_block_count": (_tfree, r"FREE BLK COUNT WRONG", "FREE BLK COUNT WRONG IN SUPERBLOCK"),
    "free_list_count": (_nfree, r"BAD FREEBLK COUNT 60", "BAD FREEBLK COUNT"),
    "free_inode_count": (_tinode, r"FREE INODE COUNT WRONG", None),
    "allocated_inode_in_free_list": (_ifree, r"ALLOCATED INODE IN IFREE LIST", "ALLOCATED INODE(S) IN IFREE LIST"),
    "no_root": (_noroot, r"ROOT INODE UNALLOCATED", "ROOT INODE UNALLOCATED"),
    "size_check": (_fsize, r"SIZE CHECK", "Size check"),
}


def damage(source, target, name):
    """copy the image `source` to `target` with the damage `name`"""
    shutil.copy(str(source), str(target))
    with open(str(target), "r+b") as f:
        fs = fs211.FileSystem(f, writable=True)
        DAMAGES[name][0](Raw(fs))
        fs._commit()


def tree(fs):
    """the whole tree as a comparable value: path -> (type, mode, uid, gid, links, contents)"""
    out = {}
    for path, ip in fs.walk("/"):
        kind = fs211.TYPES[ip.type]
        if kind == "-":
            value = fs.read(path)
        elif kind == "l":
            value = fs.readlink(path)
        elif kind in "cb":
            value = fs.rdev(ip)
        else:
            value = None
        out[path] = (kind, ip.mode & 0o7777, ip.uid, ip.gid, ip.nlink, value)
    return out
