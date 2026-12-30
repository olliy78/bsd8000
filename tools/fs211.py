"""2.11BSD (PL500) file systems in image files: create, fill, read and check them (plan M3.1).

  python3 -I tools/fs211.py mkfs IMAGE BLOCKS [-i BYTES | --inodes N] [-m GAP] [-n MODULUS] [--clean] [--time T]
  python3 -I tools/fs211.py ls|cat|get|put|putdir|mkdir|mknod|ln|symlink|mv|rm|chmod|chown|chflags|utime|df|check ...
  python3 -I tools/fs211.py COMMAND --help

Every command takes --offset BYTES and --size BYTES (the part of the image that holds the file system; K, M suffixes)
and --pdp (the byte order of a PDP-11).  Exit status 0; 1 when `check` finds damage; 2 for an error.

The on-disk format is that of PL500 as the Z8001 compiler lays out its structures: 1 KB blocks, super block in block
1, big-endian.  doc/filesystem.md describes the layout, the manifest of `putdir` and the differences from PL500.

As a module
  fs = FileSystem.mkfs(path, blocks)          FileSystem.open(path, writable=True, offset=0, size=None, pdp=False)
  fs.namei(path) -> inode number; fs.stat(path) -> Inode; fs.iterate(path) -> (name, inode number)
  fs.create(path), mkdir, mknod, link, symlink, unlink, rmdir, rename, read(path), write(path, data, offset),
  truncate, chmod, chown, chflags, utime, check() -> list of messages
Every changing call is atomic: after an exception (full disk, out of inodes) the image is as before the call.
close() (or `with`) is not needed for the data: each call writes its blocks before it returns."""
import argparse
import calendar
import functools
import os
import shlex
import struct
import sys
import time

BSIZE = 1024            # DEV_BSIZE, the block of the file system
SUPERB = 1
ROOTINO = 2
LOSTFOUNDINO = 3
NICINOD = 100
NICFREE = 50
MAXMNTLEN = 12
INOPB = 16
NINDIR = 256
NDADDR = 4
NIADDR = 3
NADDR = 7
DIRBLKSIZ = 512
MAXNAMLEN = 63
MAXSYMLINKS = 8
MAXPATHLEN = 256
MAXFN = 750             # mkfs.c: largest free list interleave modulus
MNT_CLEAN = 0x2000
MNT_WASCLEAN = 0x4000

IFMT = 0o170000
IFCHR = 0o020000
IFDIR = 0o040000
IFBLK = 0o060000
IFREG = 0o100000
IFLNK = 0o120000
IFSOCK = 0o140000
TYPES = {IFCHR: "c", IFDIR: "d", IFBLK: "b", IFREG: "-", IFLNK: "l", IFSOCK: "s"}

MAXSIZE = 0x7fffffff        # off_t
MAXFILEBLOCK = NDADDR + NINDIR + NINDIR ** 2 + NINDIR ** 3
# the default time of everything this tool writes: that of the standalone mkfs of PL500 (1995-06-08)
DEFAULT_TIME = 802671684

# ----------------------------------------------------------------------------------------------- on-disk layout
# offsets and sizes as tests/data/fs211/offsets.c prints them; tests/test_fs211_offsets.py compares
FS_SIZE = 446
FS_FIELDS = {
    "isize": (0, "H"), "fsize": (2, "L"), "nfree": (6, "h"), "free": (8, "L" * NICFREE), "ninode": (208, "h"),
    "inode": (210, "H" * NICINOD), "flock": (410, "b"), "fmod": (411, "b"), "ilock": (412, "b"), "ronly": (413, "b"),
    "time": (414, "L"), "tfree": (418, "L"), "tinode": (422, "H"), "step": (424, "h"), "cyl": (426, "h"),
    "fsmnt": (428, "s12"), "lasti": (440, "H"), "nbehind": (442, "H"), "flags": (444, "H"),
}
FBLK_SIZE = 202             # df_nfree at 0, df_free at 2
DINODE_SIZE = 64
DINODE_FIELDS = {
    "mode": (0, "H"), "nlink": (2, "H"), "uid": (4, "H"), "gid": (6, "H"), "size": (8, "L"),
    "addr": (12, "L" * NADDR), "reserved": (40, "H" * 5), "flags": (50, "H"), "atime": (52, "L"), "mtime": (56, "L"),
    "ctime": (60, "L"),
}
RDEV_OFFSET = 14            # di_addr as { u_short I_dummy; dev_t I_rdev; }
DIRHDR_SIZE = 6             # d_ino, d_reclen, d_namlen


class Codec:
    """16 and 32 bit values: big-endian (Z8001), or the middle-endian of the PDP-11 (high word first, each word
    little-endian)"""

    def __init__(self, pdp=False):
        self.pdp = pdp
        self.order = "<" if pdp else ">"

    def get16(self, buf, off, signed=False):
        return struct.unpack_from(self.order + ("h" if signed else "H"), buf, off)[0]

    def put16(self, buf, off, value):
        struct.pack_into(self.order + "H", buf, off, value & 0xffff)

    def get32(self, buf, off):
        hi, lo = struct.unpack_from(self.order + "HH", buf, off)
        return hi << 16 | lo

    def put32(self, buf, off, value):
        struct.pack_into(self.order + "HH", buf, off, value >> 16 & 0xffff, value & 0xffff)

    def unpack(self, buf, base, offset, fmt):
        off = base + offset
        if fmt[0] == "s":
            return bytes(buf[off:off + int(fmt[1:])])
        kind, count = fmt[0], len(fmt)
        if kind == "b":
            return struct.unpack_from("b", buf, off)[0]
        if kind == "L":
            out = [self.get32(buf, off + 4 * i) for i in range(count)]
        else:
            out = [self.get16(buf, off + 2 * i, kind == "h") for i in range(count)]
        return out if count > 1 else out[0]

    def pack(self, buf, base, offset, fmt, value):
        off = base + offset
        if fmt[0] == "s":
            n = int(fmt[1:])
            buf[off:off + n] = value[:n].ljust(n, b"\0")
            return
        kind, count = fmt[0], len(fmt)
        values = value if count > 1 else [value]
        assert len(values) == count
        for i, v in enumerate(values):
            if kind == "b":
                struct.pack_into("b", buf, off + i, v)
            elif kind == "L":
                self.put32(buf, off + 4 * i, v)
            else:
                self.put16(buf, off + 2 * i, v)


class Record:
    """a structure as attributes; subclasses name their fields"""
    fields = {}
    size = 0

    def __init__(self, codec=None, buf=None, base=0):
        for name, (offset, fmt) in self.fields.items():
            if buf is not None:
                value = codec.unpack(buf, base, offset, fmt)
            elif fmt[0] == "s":
                value = bytes(int(fmt[1:]))
            else:
                value = [0] * len(fmt) if len(fmt) > 1 else 0
            setattr(self, name, value)

    def store(self, codec, buf, base=0):
        for name, (offset, fmt) in self.fields.items():
            codec.pack(buf, base, offset, fmt, getattr(self, name))

    def copy(self):
        other = type(self)()
        for name in self.fields:
            value = getattr(self, name)
            setattr(other, name, list(value) if isinstance(value, list) else value)
        return other


class SuperBlock(Record):
    fields = FS_FIELDS
    size = FS_SIZE


class Inode(Record):
    fields = DINODE_FIELDS
    size = DINODE_SIZE

    number = 0

    def copy(self):
        other = super().copy()
        other.number = self.number
        return other

    @property
    def type(self):
        return self.mode & IFMT

    def rdev(self, codec):
        buf = bytearray(4 * NADDR)
        codec.pack(buf, 0, 0, "L" * NADDR, self.addr)
        return codec.get16(buf, RDEV_OFFSET - 12)

    def set_rdev(self, codec, dev):
        buf = bytearray(4 * NADDR)
        codec.put16(buf, RDEV_OFFSET - 12, dev)
        self.addr = codec.unpack(buf, 0, 0, "L" * NADDR)


def dirsiz(namlen):
    """DIRSIZ of dir.h: header, name and NUL, rounded to 4"""
    return (DIRHDR_SIZE + namlen + 1 + 3) & ~3


class Entry:
    """one record of a directory: offset in the directory, d_ino, d_reclen, name (bytes)"""

    def __init__(self, offset, ino, reclen, name):
        self.offset, self.ino, self.reclen, self.name = offset, ino, reclen, name


class FsError(Exception):
    pass


class NotFound(FsError):
    pass


class Exists(FsError):
    pass


class NotDirectory(FsError):
    pass


class IsDirectory(FsError):
    pass


class NotEmpty(FsError):
    pass


class NoSpace(FsError):
    pass


class NoInodes(FsError):
    pass


class Invalid(FsError):
    pass


class Damaged(FsError):
    """the file system is not consistent enough for the operation; run `check`"""


def atomic(method):
    """a changing method: all its blocks and the super block are written together, or nothing"""

    @functools.wraps(method)
    def run(self, *args, **kw):
        if not self.writable:
            raise FsError("the file system is open for reading only")
        if self._depth:
            return method(self, *args, **kw)
        saved = self.sb.copy()
        self._depth = 1
        try:
            # the list of free inodes is only a cache of the kernel, which scans the i-list when it is empty
            self.sb.ninode = 0
            result = method(self, *args, **kw)
            self._commit()
            return result
        except BaseException:
            self._dirty.clear()
            self.sb = saved
            self._ifirst = LOSTFOUNDINO
            raise
        finally:
            self._depth = 0

    return run


class FileSystem:
    def __init__(self, f, offset=0, size=None, pdp=False, writable=False, when=DEFAULT_TIME):
        self.f, self.offset, self.limit, self.writable = f, offset, size, writable
        self.codec = Codec(pdp)
        self.time = when            # given to everything the calls change
        self._dirty = {}
        self._depth = 0
        self._ifirst = LOSTFOUNDINO     # no free inode below this one
        buf = self._block(SUPERB)
        self.sb = SuperBlock(self.codec, buf)

    # ------------------------------------------------------------------------------------------------- opening
    @classmethod
    def open(cls, path, writable=False, offset=0, size=None, pdp=False, when=DEFAULT_TIME):
        f = open(path, "r+b" if writable else "rb")
        try:
            fs = cls(f, offset, size, pdp, writable, when)
            fs.sane()
        except BaseException:
            f.close()
            raise
        return fs

    def sane(self):
        """raise Damaged unless the sizes of the super block make sense"""
        sb = self.sb
        if not 2 < sb.isize < sb.fsize or sb.fsize > MAXSIZE // BSIZE:
            raise Damaged("SUPER BLOCK: SIZE CHECK: fsize %d isize %d (no file system here, or the other byte order)"
                          % (sb.fsize, sb.isize))
        if (sb.isize - 2) * INOPB > 0xffff:
            raise Damaged("SUPER BLOCK: SIZE CHECK: isize %d gives more inodes than 16 bits can number" % sb.isize)

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def ninodes(self):
        """the number of inodes of the i-list; they are numbered from 1"""
        return (self.sb.isize - 2) * INOPB

    # ------------------------------------------------------------------------------------------------- blocks
    def _block(self, bno):
        """-> a new bytearray with block bno"""
        if bno in self._dirty:
            return bytearray(self._dirty[bno])
        if self.limit is not None and (bno + 1) * BSIZE > self.limit:
            raise Damaged("block %d is outside the image area" % bno)
        self.f.seek(self.offset + bno * BSIZE)
        data = self.f.read(BSIZE)
        return bytearray(data.ljust(BSIZE, b"\0"))     # PL500 mkfs does not write the blocks behind the last used one

    def _write_block(self, bno, data):
        assert len(data) == BSIZE
        if self.limit is not None and (bno + 1) * BSIZE > self.limit:
            raise Damaged("block %d is outside the image area" % bno)
        self._dirty[bno] = bytes(data)

    def _commit(self):
        buf = self._block(SUPERB)
        self.sb.store(self.codec, buf)
        self._write_block(SUPERB, buf)
        for bno in sorted(self._dirty):
            self.f.seek(self.offset + bno * BSIZE)
            self.f.write(self._dirty[bno])
        self.f.flush()
        self._dirty.clear()

    def _data_block(self, bno):
        """bno checked as the kernel does (badblock)"""
        if not self.sb.isize <= bno < self.sb.fsize:
            raise Damaged("bad block %d" % bno)
        return bno

    # ---------------------------------------------------------------------------------------- free block list
    def _alloc(self):
        """balloc of ufs_alloc.c: the next free block, zeroed"""
        sb = self.sb
        if sb.nfree > NICFREE:
            raise Damaged("bad free count")
        if sb.nfree <= 0 or sb.free[sb.nfree - 1] == 0:
            raise NoSpace("file system full")
        sb.nfree -= 1
        bno = self._data_block(sb.free[sb.nfree])
        if sb.nfree <= 0:
            buf = self._block(bno)
            sb.nfree = self.codec.get16(buf, 0, True)
            sb.free = [self.codec.get32(buf, 2 + 4 * i) for i in range(NICFREE)]
        self._write_block(bno, bytes(BSIZE))
        sb.tfree -= 1
        return bno

    def _free(self, bno):
        """free of ufs_alloc.c"""
        sb = self.sb
        self._data_block(bno)
        if sb.nfree <= 0:
            sb.nfree = 1
            sb.free[0] = 0
        if sb.nfree >= NICFREE:
            self._write_fblk(bno, sb.nfree, sb.free)
            sb.nfree = 0
        sb.free[sb.nfree] = bno
        sb.nfree += 1
        sb.tfree += 1

    def _write_fblk(self, bno, nfree, free):
        buf = bytearray(BSIZE)
        self.codec.put16(buf, 0, nfree)
        for i in range(NICFREE):
            self.codec.put32(buf, 2 + 4 * i, free[i])
        self._write_block(bno, buf)

    def free_list(self):
        """-> the free blocks in the order of allocation (chain blocks included); Damaged for a broken list"""
        out, seen = [], set()
        nfree, free = self.sb.nfree, list(self.sb.free)
        while nfree > 0:
            if nfree > NICFREE:
                raise Damaged("bad free block count")
            for i in range(nfree - 1, -1, -1):
                bno = free[i]
                if bno == 0 and i == 0:
                    return out
                if bno in seen or not self.sb.isize <= bno < self.sb.fsize:
                    raise Damaged("bad free list at block %d" % bno)
                seen.add(bno)
                out.append(bno)
            buf = self._block(free[0])
            nfree = self.codec.get16(buf, 0, True)
            free = [self.codec.get32(buf, 2 + 4 * i) for i in range(NICFREE)]
        return out

    # ------------------------------------------------------------------------------------------------- inodes
    def _ipos(self, ino):
        if not 1 <= ino <= self.ninodes:
            raise Damaged("inode %d out of range" % ino)
        return (ino + 2 * INOPB - 1) // INOPB, (ino + 2 * INOPB - 1) % INOPB * DINODE_SIZE

    def iget(self, ino):
        bno, off = self._ipos(ino)
        ip = Inode(self.codec, self._block(bno), off)
        ip.number = ino
        return ip

    def iput(self, ip):
        bno, off = self._ipos(ip.number)
        buf = self._block(bno)
        ip.store(self.codec, buf, off)
        self._write_block(bno, buf)

    def _ialloc(self, mode, uid, gid, nlink=1):
        """the lowest free inode, filled.  Never the last inode of the i-list: PL500's fsck takes a directory entry
        with that number for damaged (doc/filesystem.md)."""
        for ino in range(self._ifirst, self.ninodes):
            if self.iget(ino).mode == 0:
                break
        else:
            raise NoInodes("no inodes free")
        self._ifirst = ino + 1
        ip = Inode()
        ip.number = ino
        ip.mode, ip.uid, ip.gid, ip.nlink = mode, uid, gid, nlink
        ip.atime = ip.mtime = ip.ctime = self.time
        self.sb.tinode -= 1
        self.iput(ip)
        return ip

    def _ifree(self, ip):
        empty = Inode()
        empty.number = ip.number
        self.iput(empty)
        self._ifirst = max(LOSTFOUNDINO, min(self._ifirst, ip.number))
        self.sb.tinode += 1

    # --------------------------------------------------------------------------------------------------- bmap
    def _slot(self, bn):
        """logical block -> [index in di_addr, index in each indirect block ...]"""
        if bn < 0 or bn >= MAXFILEBLOCK:
            raise Invalid("file too large")
        if bn < NDADDR:
            return [bn]
        bn -= NDADDR
        for level in range(1, NIADDR + 1):
            if bn < NINDIR ** level:
                return [NDADDR + level - 1] + [bn // NINDIR ** k % NINDIR for k in range(level - 1, -1, -1)]
            bn -= NINDIR ** level
        raise Invalid("file too large")

    def bmap(self, ip, bn, alloc=False):
        """-> the disk block of logical block bn of the inode, 0 for a hole; with alloc, missing blocks are taken
        from the free list (the caller stores the inode)"""
        path = self._slot(bn)
        bno = ip.addr[path[0]]
        if not bno:
            if not alloc:
                return 0
            bno = ip.addr[path[0]] = self._alloc()
        self._data_block(bno)
        for index in path[1:]:
            buf = self._block(bno)
            nxt = self.codec.get32(buf, 4 * index)
            if not nxt:
                if not alloc:
                    return 0
                nxt = self._alloc()
                self.codec.put32(buf, 4 * index, nxt)
                self._write_block(bno, buf)
            bno = self._data_block(nxt)
        return bno

    # --------------------------------------------------------------------------------------- reading, writing
    def _read(self, ip, offset, count):
        count = max(0, min(count, ip.size - offset))
        out = bytearray()
        while count:
            bn, start = offset // BSIZE, offset % BSIZE
            n = min(count, BSIZE - start)
            bno = self.bmap(ip, bn)
            out += self._block(bno)[start:start + n] if bno else bytes(n)
            offset += n
            count -= n
        return bytes(out)

    def _write(self, ip, offset, data):
        if offset < 0 or offset + len(data) > MAXSIZE:
            raise Invalid("file too large")
        pos = 0
        while pos < len(data):
            bn, start = (offset + pos) // BSIZE, (offset + pos) % BSIZE
            n = min(len(data) - pos, BSIZE - start)
            bno = self.bmap(ip, bn, alloc=True)
            buf = self._block(bno) if n < BSIZE else bytearray(BSIZE)
            buf[start:start + n] = data[pos:pos + n]
            self._write_block(bno, buf)
            pos += n
        if data:
            ip.size = max(ip.size, offset + len(data))
        ip.mtime = ip.ctime = self.time
        self.iput(ip)

    def _truncate_tree(self, bno, level, last):
        """indirtrunc: free what lies behind logical block `last` (relative to this indirect block, -1: all), from the
        end; level 1 is a single indirect block"""
        buf = self._block(self._data_block(bno))
        span = NINDIR ** (level - 1)
        for i in range(NINDIR - 1, -1, -1):
            nxt = self.codec.get32(buf, 4 * i)
            if not nxt:
                continue
            if i * span > last:
                if level > 1:
                    self._truncate_tree(nxt, level - 1, -1)
                self._free(nxt)
                self.codec.put32(buf, 4 * i, 0)
            elif level > 1 and (i + 1) * span - 1 > last:
                self._truncate_tree(nxt, level - 1, last - i * span)
        if last >= 0:
            self._write_block(bno, buf)

    def _truncate(self, ip, length):
        """itrunc of ufs_inode.c; the caller stores the inode"""
        if not 0 <= length <= MAXSIZE:
            raise Invalid("bad length %d" % length)
        if length > ip.size:
            self.bmap(ip, (length - 1) // BSIZE, alloc=True)
        elif length < ip.size:
            last = (length + BSIZE - 1) // BSIZE - 1
            if length % BSIZE:
                bno = self.bmap(ip, length // BSIZE, alloc=True)
                buf = self._block(bno)
                buf[length % BSIZE:] = bytes(BSIZE - length % BSIZE)
                self._write_block(bno, buf)
            first = [NDADDR, NDADDR + NINDIR, NDADDR + NINDIR + NINDIR ** 2]
            for level in (3, 2, 1):
                bno = ip.addr[NDADDR + level - 1]
                if not bno:
                    continue
                rel = max(-1, last - first[level - 1])
                if rel >= NINDIR ** level - 1:
                    continue
                self._truncate_tree(bno, level, rel)
                if rel < 0:
                    self._free(bno)
                    ip.addr[NDADDR + level - 1] = 0
            for i in range(NDADDR - 1, last, -1):
                if ip.addr[i]:
                    self._free(ip.addr[i])
                    ip.addr[i] = 0
        ip.size = length

    # ------------------------------------------------------------------------------------------- directories
    def entries(self, ip):
        """-> the records of a directory, free ones included; Damaged where the kernel would report a mangled one"""
        if ip.type != IFDIR:
            raise NotDirectory("inode %d is not a directory" % ip.number)
        if ip.size > self.sb.fsize * BSIZE:
            raise Damaged("directory %d: size %d" % (ip.number, ip.size))
        data = self._read(ip, 0, ip.size)
        off = 0
        while off < len(data):
            if off + DIRHDR_SIZE > len(data):
                raise Damaged("directory %d: cut off at %d" % (ip.number, off))
            ino, reclen, namlen = (self.codec.get16(data, off + i) for i in (0, 2, 4))
            if reclen % 4 or reclen < dirsiz(namlen) or reclen > DIRBLKSIZ - off % DIRBLKSIZ or namlen > MAXNAMLEN:
                raise Damaged("directory %d: mangled entry at %d" % (ip.number, off))
            yield Entry(off, ino, reclen, data[off + DIRHDR_SIZE:off + DIRHDR_SIZE + namlen])
            off += reclen

    def _entry_bytes(self, ino, reclen, name):
        buf = bytearray(dirsiz(len(name)))
        for i, v in enumerate((ino, reclen, len(name))):
            self.codec.put16(buf, 2 * i, v)
        buf[DIRHDR_SIZE:DIRHDR_SIZE + len(name)] = name
        return bytes(buf)

    def _lookup(self, dp, name):
        """-> Entry of `name` (bytes) or None"""
        for e in self.entries(dp):
            if e.ino and e.name == name:
                return e
        return None

    def _direnter(self, dp, name, ino):
        """the slot search of namei and direnter of ufs_namei.c: take the first record with enough room, else compact
        a 512 byte chunk, else append a chunk; cut trailing empty chunks off"""
        need = dirsiz(len(name))
        entries = list(self.entries(dp))
        slot = None             # (first, last) index of the records that give the room
        chunk_free, chunk_first, compact = 0, None, False
        for k, e in enumerate(entries):
            if e.offset % DIRBLKSIZ == 0 and not compact:
                chunk_free, chunk_first = 0, None
            size = e.reclen - (dirsiz(len(e.name)) if e.ino else 0)
            if size > 0:
                if size >= need:
                    slot = (k, k)
                    break
                if not compact:
                    chunk_free += size
                    if chunk_first is None:
                        chunk_first = k
                    if chunk_free >= need:
                        compact = True
                        slot = (chunk_first, k)
        if slot is None:
            offset = (dp.size + DIRBLKSIZ - 1) // DIRBLKSIZ * DIRBLKSIZ
            chunk = bytearray(DIRBLKSIZ)
            chunk[:need] = self._entry_bytes(ino, DIRBLKSIZ, name)
            self._write(dp, offset, bytes(chunk))
            return
        first, last = entries[slot[0]], entries[slot[1]]
        base = first.offset
        area = bytearray(self._read(dp, base, last.offset + last.reclen - base))
        kept = [e for e in entries[slot[0]:slot[1] + 1] if e.ino]
        pos = 0
        for e in kept[:-1]:
            raw = self._entry_bytes(e.ino, dirsiz(len(e.name)), e.name)
            area[pos:pos + len(raw)] = raw
            pos += len(raw)
        if kept:
            e = kept[-1]
            size = dirsiz(len(e.name))
            if len(area) - pos - size >= need:
                raw = self._entry_bytes(e.ino, size, e.name)
                area[pos:pos + size] = raw
                pos += size
            else:
                raise Damaged("directory %d: no room after compaction" % dp.number)
        raw = self._entry_bytes(ino, len(area) - pos, name)
        area[pos:pos + len(raw)] = raw
        used = [e.offset + e.reclen for e in entries if e.ino]
        end = max(used + [base + len(area)])
        self._write(dp, base, bytes(area))
        end = (end + DIRBLKSIZ - 1) // DIRBLKSIZ * DIRBLKSIZ
        if end < dp.size:
            self._truncate(dp, end)
            self.iput(dp)

    def _dirremove(self, dp, name):
        prev = None
        for e in self.entries(dp):
            if e.ino and e.name == name:
                if e.offset % DIRBLKSIZ == 0:
                    self._write(dp, e.offset, self._entry_bytes(0, e.reclen, e.name))
                else:
                    buf = bytearray(2)
                    self.codec.put16(buf, 0, prev.reclen + e.reclen)
                    self._write(dp, prev.offset + 2, bytes(buf))
                return
            prev = e
        raise NotFound(name.decode("latin-1"))

    def _dirrewrite(self, dp, name, ino):
        e = self._lookup(dp, name)
        if not e:
            raise NotFound(name.decode("latin-1"))
        buf = bytearray(2)
        self.codec.put16(buf, 0, ino)
        self._write(dp, e.offset, bytes(buf))

    # ------------------------------------------------------------------------------------------------- names
    @staticmethod
    def _component(name):
        raw = name.encode("utf-8", "surrogateescape")
        if not raw or len(raw) > MAXNAMLEN:
            raise Invalid("name %r: 1 to %d bytes" % (name, MAXNAMLEN))
        if any(c == 0 or c == 0x2f or c & 0x80 for c in raw):      # namei: EINVAL for bytes with 0200
            raise Invalid("name %r: not a 7 bit file name" % name)
        return raw

    def namei(self, path, follow=True):
        """-> inode number.  Paths are absolute or relative to the root; with follow=False a symbolic link as the last
        component is not followed.  There is no limit on the length of the path (the kernel takes 255 bytes at once)."""
        parts = [p for p in path.split("/") if p]
        ino, links, k = ROOTINO, 0, 0
        slash = path.endswith("/")
        while k < len(parts):
            dp = self.iget(ino)
            if dp.type != IFDIR:
                raise NotDirectory("%s: not a directory" % path)
            raw = parts[k].encode("utf-8", "surrogateescape")
            if len(raw) > MAXNAMLEN:
                raise Invalid("%s: name too long" % path)
            e = self._lookup(dp, raw)
            if not e:
                raise NotFound("%s: no such file or directory" % path)
            ip = self.iget(e.ino)
            k += 1
            if ip.type == IFLNK and (follow or slash or k < len(parts)):
                links += 1
                if links > MAXSYMLINKS:
                    raise Invalid("%s: too many symbolic links" % path)
                target = self._read(ip, 0, ip.size).decode("utf-8", "surrogateescape")
                parts = [p for p in target.split("/") if p] + parts[k:]
                k = 0
                if target.startswith("/"):
                    ino = ROOTINO
                continue
            ino = e.ino
        if slash and self.iget(ino).type != IFDIR:
            raise NotDirectory("%s: not a directory" % path)
        return ino

    def _parent(self, path):
        """-> (inode of the directory that holds `path`, last component as bytes)"""
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise Invalid("%r names the root directory" % path)
        name = parts[-1]
        if name in (".", ".."):
            raise Invalid("%s: '.' and '..' cannot be changed" % path)
        dp = self.iget(self.namei("/".join(parts[:-1])))
        if dp.type != IFDIR:
            raise NotDirectory("%s: not a directory" % path)
        return dp, self._component(name)

    def _new_name(self, path):
        dp, name = self._parent(path)
        if self._lookup(dp, name):
            raise Exists("%s: file exists" % path)
        return dp, name

    def exists(self, path, follow=False):
        try:
            self.namei(path, follow)
        except (NotFound, NotDirectory):
            return False
        return True

    def stat(self, path, follow=False):
        return self.iget(self.namei(path, follow))

    def iterate(self, path="/"):
        """-> (name, inode number) of every entry of a directory, "." and ".." included"""
        for e in list(self.entries(self.iget(self.namei(path)))):
            if e.ino:
                yield e.name.decode("utf-8", "surrogateescape"), e.ino

    def listdir(self, path="/"):
        """-> the names without "." and "..".  Damaged for a name no file system call could have made (it could lead
        `get` out of its target directory)."""
        names = [n for n, _ in self.iterate(path) if n not in (".", "..")]
        if len(set(names)) != len(names) or any(not n or "/" in n or "\0" in n for n in names):
            raise Damaged("%s: duplicate or impossible file name" % path)
        return names

    def walk(self, path="/", above=()):
        """-> (path, Inode) of everything below `path`, directories before their contents, names sorted"""
        base = path.rstrip("/")
        above = above + (self.namei(path),)
        for name in sorted(self.listdir(path)):
            p = base + "/" + name
            ip = self.stat(p)
            yield p, ip
            if ip.type == IFDIR:
                if ip.number in above:
                    raise Damaged("%s: directory loop" % p)
                yield from self.walk(p, above)

    def read(self, path, offset=0, count=None):
        ip = self.iget(self.namei(path))
        if ip.type == IFDIR:
            raise IsDirectory("%s: is a directory" % path)
        if ip.type in (IFCHR, IFBLK):
            raise Invalid("%s: is a device" % path)
        return self._read(ip, offset, ip.size if count is None else count)

    def readlink(self, path):
        ip = self.stat(path)
        if ip.type != IFLNK:
            raise Invalid("%s: not a symbolic link" % path)
        return self._read(ip, 0, ip.size).decode("utf-8", "surrogateescape")

    def rdev(self, ip):
        """-> (major, minor) of a device inode"""
        dev = ip.rdev(self.codec)
        return dev >> 8, dev & 0xff

    # ---------------------------------------------------------------------------------------------- changing
    def _make(self, path, mode, uid, gid):
        dp, name = self._new_name(path)
        ip = self._ialloc(mode, uid, dp.gid if gid is None else gid)
        self._direnter(dp, name, ip.number)
        return ip

    @atomic
    def create(self, path, data=b"", mode=0o644, uid=0, gid=None):
        ip = self._make(path, IFREG | mode & 0o7777, uid, gid)
        self._write(ip, 0, data)
        return ip.number

    @atomic
    def write(self, path, data, offset=0):
        ip = self.iget(self.namei(path))
        if ip.type != IFREG:
            raise Invalid("%s: not a regular file" % path)
        self._write(ip, offset, data)

    @atomic
    def replace(self, path, data):
        """new contents for an existing regular file"""
        self.truncate(path, 0)
        self.write(path, data)

    @atomic
    def truncate(self, path, length):
        ip = self.iget(self.namei(path))
        if ip.type != IFREG:
            raise Invalid("%s: not a regular file" % path)
        self._truncate(ip, length)
        ip.mtime = ip.ctime = self.time
        self.iput(ip)

    @atomic
    def mkdir(self, path, mode=0o755, uid=0, gid=None):
        dp, name = self._new_name(path)
        if dp.nlink >= 0x7fff:
            raise Invalid("too many links")
        ip = self._ialloc(IFDIR | mode & 0o7777, uid, dp.gid if gid is None else gid, nlink=2)
        dots = bytearray(20)        # mastertemplate of ufs_syscalls.c
        dots[0:8] = self._entry_bytes(ip.number, 8, b".")[:8]
        dots[8:20] = self._entry_bytes(dp.number, DIRBLKSIZ - 8, b"..")
        self._write(ip, 0, bytes(dots))
        ip.size = DIRBLKSIZ
        self.iput(ip)
        dp.nlink += 1
        dp.ctime = self.time
        self.iput(dp)
        self._direnter(dp, name, ip.number)
        return ip.number

    @atomic
    def mknod(self, path, kind, major, minor, mode=0o644, uid=0, gid=None):
        """kind "c" or "b\""""
        if kind not in ("c", "b"):
            raise Invalid("device type %r: c or b" % kind)
        if not (0 <= major <= 255 and 0 <= minor <= 255):
            raise Invalid("major and minor: 0 to 255")
        ip = self._make(path, (IFCHR if kind == "c" else IFBLK) | mode & 0o7777, uid, gid)
        ip.set_rdev(self.codec, major << 8 | minor)
        self.iput(ip)
        return ip.number

    @atomic
    def symlink(self, target, path, mode=0o777, uid=0, gid=None):
        raw = target.encode("utf-8", "surrogateescape")
        if len(raw) >= MAXPATHLEN or 0 in raw:
            raise Invalid("bad link target")
        ip = self._make(path, IFLNK | mode & 0o7777, uid, gid)
        self._write(ip, 0, raw)
        return ip.number

    @atomic
    def link(self, old, new):
        ip = self.iget(self.namei(old, follow=False))
        if ip.type == IFDIR:
            raise IsDirectory("%s: is a directory" % old)
        if ip.nlink >= 0x7fff:
            raise Invalid("too many links")
        dp, name = self._new_name(new)
        ip.nlink += 1
        ip.ctime = self.time
        self.iput(ip)
        self._direnter(dp, name, ip.number)

    def _drop(self, ip):
        """one link less; the last one frees blocks and inode"""
        ip.nlink -= 1
        ip.ctime = self.time
        if ip.nlink <= 0:
            if ip.type not in (IFCHR, IFBLK):
                self._truncate(ip, 0)
            self._ifree(ip)
        else:
            self.iput(ip)

    def _is_empty(self, ip):
        return all(e.name in (b".", b"..") for e in self.entries(ip) if e.ino)

    def _remove_dir(self, dp, name, ip):
        if not self._is_empty(ip):
            raise NotEmpty("%s: directory not empty" % name.decode("latin-1"))
        self._dirremove(dp, name)
        dp.nlink -= 1
        dp.ctime = self.time
        self.iput(dp)
        self._truncate(ip, 0)
        self._ifree(ip)

    @atomic
    def unlink(self, path):
        dp, name = self._parent(path)
        e = self._lookup(dp, name)
        if not e:
            raise NotFound("%s: no such file or directory" % path)
        ip = self.iget(e.ino)
        if ip.type == IFDIR:
            raise IsDirectory("%s: is a directory" % path)
        self._dirremove(dp, name)
        self._drop(ip)

    @atomic
    def rmdir(self, path):
        dp, name = self._parent(path)
        e = self._lookup(dp, name)
        if not e:
            raise NotFound("%s: no such file or directory" % path)
        ip = self.iget(e.ino)
        if ip.type != IFDIR:
            raise NotDirectory("%s: not a directory" % path)
        self._remove_dir(dp, name, ip)

    @atomic
    def remove_tree(self, path):
        ip = self.stat(path)
        if ip.type != IFDIR:
            self.unlink(path)
            return
        for name in self.listdir(path):
            self.remove_tree(path.rstrip("/") + "/" + name)
        self.rmdir(path)

    @atomic
    def rename(self, old, new):
        sdp, sname = self._parent(old)
        e = self._lookup(sdp, sname)
        if not e:
            raise NotFound("%s: no such file or directory" % old)
        ip = self.iget(e.ino)
        tdp, tname = self._parent(new)
        if ip.type == IFDIR:
            up, seen = tdp, set()
            while up.number != ROOTINO and up.number not in seen:
                if up.number == ip.number:
                    raise Invalid("%s: cannot move a directory into itself" % new)
                seen.add(up.number)
                up = self.iget(self._lookup(up, b"..").ino)
            if ip.number == tdp.number:
                raise Invalid("%s: cannot move a directory into itself" % new)
        target = self._lookup(tdp, tname)
        if target and target.ino == ip.number:
            return
        if target:
            tip = self.iget(target.ino)
            if ip.type == IFDIR and tip.type != IFDIR:
                raise NotDirectory("%s: not a directory" % new)
            if ip.type != IFDIR and tip.type == IFDIR:
                raise IsDirectory("%s: is a directory" % new)
            if tip.type == IFDIR:
                self._remove_dir(tdp, tname, tip)
            else:
                self._dirremove(tdp, tname)
                self._drop(tip)
        tdp = self.iget(tdp.number)
        self._direnter(tdp, tname, ip.number)
        sdp = self.iget(sdp.number)
        self._dirremove(sdp, sname)
        ip = self.iget(ip.number)
        if ip.type == IFDIR and sdp.number != tdp.number:
            self._dirrewrite(ip, b"..", tdp.number)
            sdp = self.iget(sdp.number)
            sdp.nlink -= 1
            self.iput(sdp)
            tdp = self.iget(tdp.number)
            tdp.nlink += 1
            self.iput(tdp)
        ip = self.iget(ip.number)
        ip.ctime = self.time
        self.iput(ip)

    def _change(self, path, follow, **fields):
        ip = self.iget(self.namei(path, follow))
        for name, value in fields.items():
            setattr(ip, name, value)
        self.iput(ip)

    @atomic
    def chmod(self, path, mode, follow=True):
        ip = self.iget(self.namei(path, follow))
        self._change(path, follow, mode=ip.mode & IFMT | mode & 0o7777, ctime=self.time)

    @atomic
    def chown(self, path, uid=None, gid=None, follow=False):
        fields = {"ctime": self.time}
        for name, value in (("uid", uid), ("gid", gid)):
            if value is not None:
                if not 0 <= value <= 0xffff:
                    raise Invalid("%s: 0 to 65535" % name)
                fields[name] = value
        self._change(path, follow, **fields)

    @atomic
    def chflags(self, path, flags, follow=True):
        if not 0 <= flags <= 0xffff:
            raise Invalid("flags: 16 bits")
        self._change(path, follow, flags=flags, ctime=self.time)

    @atomic
    def utime(self, path, atime, mtime=None, follow=True):
        check_time(atime)
        mtime = atime if mtime is None else check_time(mtime)
        self._change(path, follow, atime=atime, mtime=mtime, ctime=self.time)

    @atomic
    def set_times(self, path, when):
        """all three times of a file (manifests)"""
        check_time(when)
        self._change(path, False, atime=when, mtime=when, ctime=when)

    @atomic
    def set_clean(self, clean=True):
        self.sb.flags = self.sb.flags | MNT_CLEAN if clean else self.sb.flags & ~MNT_CLEAN

    def df(self):
        """-> dict: data blocks and inodes, total, used, free"""
        total = self.sb.fsize - self.sb.isize
        return {"blocks": total, "used": total - self.sb.tfree, "free": self.sb.tfree,
                "inodes": self.ninodes, "iused": self.ninodes - self.sb.tinode, "ifree": self.sb.tinode}

    def check(self):
        """-> list of messages, one for each damage; empty for a consistent file system.  Nothing is written."""
        return Checker(self).run()

    # -------------------------------------------------------------------------------------------------- mkfs
    @classmethod
    def mkfs(cls, path, blocks, bytes_per_inode=4096, gap=2, modulus=100, offset=0, size=None, pdp=False,
             when=DEFAULT_TIME, clean=False, inodes=None):
        """make a file system of `blocks` blocks as mkfs of PL500 does with -s blocks -i -m -n -> FileSystem, open for
        writing.  Without offset and size the image file is created anew."""
        check_time(when)
        if not 0 < blocks <= MAXSIZE // BSIZE:
            raise Invalid("size: 1 to %d blocks" % (MAXSIZE // BSIZE))
        if bytes_per_inode <= 0:
            raise Invalid("bytes per inode: more than 0")
        if modulus <= 0 or modulus >= MAXFN:
            modulus = MAXFN
        if gap <= 0 or gap > modulus:
            gap = 3
        if inodes is None:
            inodes = blocks * BSIZE // bytes_per_inode
        n = max(1, min(inodes // INOPB, 65500 // INOPB))
        isize = n + 2
        if isize >= blocks:
            raise Invalid("%d/%d: bad ratio" % (blocks, isize - 2))
        if size is not None and blocks * BSIZE > size:
            raise Invalid("%d blocks do not fit into %d bytes" % (blocks, size))
        whole = not offset and size is None
        flags = os.O_RDWR | os.O_CREAT | (os.O_TRUNC if whole else 0)
        f = os.fdopen(os.open(path, flags, 0o666), "r+b")
        try:
            end = offset + blocks * BSIZE
            if os.fstat(f.fileno()).st_size < end:
                f.truncate(end)
            fs = cls(f, offset, size, pdp, True, when)
            fs.sb = SuperBlock()
            fs._depth = 1
            fs._format(blocks, isize, gap, modulus)
            if clean:
                fs.sb.flags |= MNT_CLEAN
            fs._write_block(SUPERB, bytes(BSIZE))
            fs._commit()
            fs._depth = 0
        except BaseException:
            f.close()
            raise
        return fs

    def _format(self, blocks, isize, gap, modulus):
        sb = self.sb
        sb.fsize, sb.isize, sb.step, sb.cyl, sb.time = blocks, isize, gap, modulus, self.time
        for bno in range(2, isize):
            self._write_block(bno, bytes(BSIZE))
        sb.tinode = (isize - 2) * INOPB

        # bflist of mkfs.c
        taken, address, i = [False] * modulus, [0] * modulus, 0
        for j in range(modulus):
            while taken[i]:
                i = (i + 1) % modulus
            address[j] = i + 1
            taken[i] = True
            i = (i + gap) % modulus

        def bfree(bno):
            if bno:
                sb.tfree += 1
            if sb.nfree >= NICFREE:
                self._write_fblk(bno, sb.nfree, sb.free)
                sb.nfree = 0
            sb.free[sb.nfree] = bno
            sb.nfree += 1

        bfree(0)
        d = blocks - 1
        while d % modulus:
            d += 1
        while d > 0:
            for i in range(modulus):
                f = d - address[i]
                if isize <= f < blocks:
                    bfree(f)
            d -= modulus

        def inode(ino, mode, nlink=0, size=0, block=0, times=True):
            ip = Inode()
            ip.number, ip.mode, ip.nlink, ip.size = ino, mode, nlink, size
            ip.addr[0] = block
            if times:
                ip.atime = ip.mtime = ip.ctime = self.time
            sb.tinode -= 1
            self.iput(ip)

        inode(1, IFREG, times=False)        # "inode 1 is a historical hack"

        # fsinit: one buffer serves both directories, so the second chunk of lost+found stays in the root's block
        buf = bytearray(BSIZE)

        def makedir(entries):
            pos = 0
            for k, (ino, name) in enumerate(entries):
                reclen = dirsiz(len(name)) if k < len(entries) - 1 else DIRBLKSIZ - pos
                raw = self._entry_bytes(ino, reclen, name)
                buf[pos:pos + len(raw)] = raw
                pos += len(raw)

        makedir([(LOSTFOUNDINO, b"."), (ROOTINO, b"..")])
        # mkfs.c fills the second chunk of lost+found with one empty entry
        empty = self._entry_bytes(0, DIRBLKSIZ, b"")
        buf[DIRBLKSIZ:DIRBLKSIZ + len(empty)] = empty

        bno = self._alloc()
        self._write_block(bno, buf)
        inode(LOSTFOUNDINO, IFDIR | 0o755, 2, BSIZE, bno)
        makedir([(ROOTINO, b"."), (ROOTINO, b".."), (LOSTFOUNDINO, b"lost+found")])
        bno = self._alloc()
        self._write_block(bno, buf)
        inode(ROOTINO, IFDIR | 0o755, 3, DIRBLKSIZ, bno)


def check_time(t):
    if not 0 <= t <= MAXSIZE:
        raise Invalid("time %d out of range" % t)
    return t


# ---------------------------------------------------------------------------------------------------------- check

class Checker:
    """what fsck of PL500 checks (phases 1 to 5), without repair"""

    def __init__(self, fs):
        self.fs = fs
        self.messages = []
        self.owner = {}             # block -> first inode that uses it
        self.inodes = {}            # number -> Inode of every allocated inode (2 and up)
        self.refs = {}              # number -> directory entries that name it
        self.parent = {}            # directory -> the directory that names it

    def say(self, text):
        self.messages.append(text)

    def run(self):
        try:
            self.fs.sane()
        except Damaged as e:
            self.say(str(e))
            return self.messages
        if self.fs.limit is not None and self.fs.sb.fsize * BSIZE > self.fs.limit:
            self.say("SUPER BLOCK: SIZE CHECK: fsize %d is larger than the image area" % self.fs.sb.fsize)
            return self.messages
        self.blocks()
        self.tree()
        self.links()
        self.free_blocks()
        self.free_inodes()
        return self.messages

    # phase 1
    def blocks(self):
        for ino in range(ROOTINO, self.fs.ninodes + 1):
            ip = self.fs.iget(ino)
            if not ip.type:
                if ip.mode or ip.size or any(ip.addr):
                    self.say("PARTIALLY ALLOCATED INODE I=%d" % ino)
                continue
            self.inodes[ino] = ip
            if ip.type not in TYPES:
                self.say("UNKNOWN FILE TYPE I=%d mode %o" % (ino, ip.mode))
                continue
            if ip.size > MAXSIZE:
                self.say("BAD SIZE I=%d size %d" % (ino, ip.size - (1 << 32)))
                continue
            if ip.type in (IFCHR, IFBLK):
                if any(ip.addr[1:]):
                    self.say("BAD BLOCK ADDRESS IN DEVICE I=%d" % ino)
                continue
            if not ip.size and any(ip.addr):
                self.say("SIZE=0 FILE HAS ALLOCATED BLOCKS I=%d" % ino)
            used = (ip.size + BSIZE - 1) // BSIZE
            start = 0
            for i in range(NADDR):
                level = max(0, i - NDADDR + 1)
                if ip.addr[i]:
                    if ip.size and start >= used:
                        self.say("BLOCK BEYOND SIZE I=%d di_addr[%d]" % (ino, i))
                    self.block(ino, ip.addr[i], level, start, used if ip.size else None)
                start += NINDIR ** level

    def block(self, ino, bno, level, start, used):
        sb = self.fs.sb
        if not sb.isize <= bno < sb.fsize:
            self.say("BAD BLOCK %d I=%d" % (bno, ino))
            return
        if bno in self.owner:
            self.say("DUP BLOCK %d I=%d (also I=%d)" % (bno, ino, self.owner[bno]))
            return
        self.owner[bno] = ino
        if not level:
            return
        buf = self.fs._block(bno)
        span = NINDIR ** (level - 1)
        cut = False
        for i in range(NINDIR):
            nxt = self.fs.codec.get32(buf, 4 * i)
            if not nxt:
                continue
            first = start + i * span
            if used is not None and first >= used and start < used and not cut:
                self.say("PARTIALLY TRUNCATED INODE I=%d" % ino)
                cut = True
            self.block(ino, nxt, level - 1, first, used)

    # phase 2
    def tree(self):
        root = self.inodes.get(ROOTINO)
        if root is None:
            self.say("ROOT INODE UNALLOCATED")
            return
        if root.type != IFDIR:
            self.say("ROOT INODE NOT DIRECTORY")
            return
        self.parent[ROOTINO] = ROOTINO
        todo = [(ROOTINO, "")]
        done = set()
        while todo:
            ino, path = todo.pop()
            done.add(ino)
            todo += self.directory(ino, path)
        # phase 3: directories that the root does not reach
        lost = sorted(i for i, ip in self.inodes.items() if ip.type == IFDIR and i not in done)
        named = set()               # what another lost directory names: only the head of a lost tree is reported
        for ino in lost:
            count = len(self.messages)
            named.update(e.ino for e in self.records(ino, self.inodes[ino], "?")
                         if e.ino != ino and e.name not in (b".", b".."))
            del self.messages[count:]
        for ino in sorted(lost, key=lambda i: (i in named, i)):
            if ino in done:
                continue
            self.say("UNREF DIR I=%d" % ino)
            # its contents are checked and counted as referenced, so that only the head of a lost tree is reported
            start = [(ino, "?")]
            self.parent[ino] = None
            while start:
                d, path = start.pop()
                done.add(d)
                start += self.directory(d, path)

    def records(self, ino, ip, path):
        """-> [Entry] of a directory; every mangled chunk is reported and skipped, as dircheck does"""
        fs = self.fs
        out = []
        data = bytearray()
        for bn in range((ip.size + BSIZE - 1) // BSIZE):
            try:
                bno = fs.bmap(ip, bn)
            except FsError:
                bno = 0
            if not bno:
                self.say("DIRECTORY %s I=%d HAS A HOLE" % (path or "/", ino))
                break
            data += fs._block(bno)
        limit = min(len(data), ip.size)
        for chunk in range(0, limit, DIRBLKSIZ):
            off = chunk
            while off < chunk + DIRBLKSIZ:
                room = chunk + DIRBLKSIZ - off
                ok = room >= DIRHDR_SIZE
                if ok:
                    e_ino, reclen, namlen = (fs.codec.get16(data, off + i) for i in (0, 2, 4))
                    ok = (e_ino < fs.ninodes and 0 < reclen <= room and not reclen % 4
                          and reclen >= dirsiz(namlen) and namlen <= MAXNAMLEN)
                if ok:
                    name = bytes(data[off + DIRHDR_SIZE:off + DIRHDR_SIZE + namlen])
                    if e_ino:
                        ok = (not any(c == 0 or c & 0x80 for c in name)
                              and data[off + DIRHDR_SIZE + namlen] == 0)
                if not ok:
                    self.say("DIRECTORY CORRUPTED %s I=%d offset %d" % (path or "/", ino, off))
                    break
                out.append(Entry(off, e_ino, reclen, name))
                off += reclen
        return out

    def directory(self, ino, path):
        """check one directory, count its references -> [(subdirectory, path)] still to be checked"""
        ip = self.inodes[ino]
        where = path or "/"
        if ip.size == 0:
            self.say("ZERO LENGTH DIRECTORY %s I=%d" % (where, ino))
            return []
        if ip.size > self.fs.sb.fsize * BSIZE or ip.size > MAXSIZE:
            self.say("BAD SIZE I=%d: directory of %d bytes" % (ino, ip.size))
            return []
        if ip.size % DIRBLKSIZ:
            self.say("DIRECTORY %s I=%d: LENGTH %d NOT MULTIPLE OF %d" % (where, ino, ip.size, DIRBLKSIZ))
        entries = self.records(ino, ip, path)
        parent = self.parent.get(ino)
        first = entries[0] if entries else None
        second = entries[1] if len(entries) > 1 else None
        if not (first and first.ino and first.name == b"."):
            self.say("MISSING '.' %s I=%d" % (where, ino))
        else:
            if first.ino != ino:
                self.say("BAD INODE NUMBER FOR '.' %s I=%d" % (where, ino))
            self.refs[ino] = self.refs.get(ino, 0) + 1
        if not (second and second.ino and second.name == b".."):
            self.say("MISSING '..' %s I=%d" % (where, ino))
        elif parent is None:
            if second.ino in self.inodes:
                self.refs[second.ino] = self.refs.get(second.ino, 0) + 1
        else:
            if second.ino != parent:
                self.say("BAD INODE NUMBER FOR '..' %s I=%d" % (where, ino))
            self.refs[parent] = self.refs.get(parent, 0) + 1
        below, names = [], set()
        for k, e in enumerate(entries):
            if not e.ino:
                continue
            text = e.name.decode("latin-1")
            child = path + "/" + text
            if e.name in (b".", b".."):
                if k >= 2:
                    self.say("EXTRA '%s' ENTRY %s I=%d" % (text, where, ino))
                continue
            if b"/" in e.name or not e.name:
                self.say("BAD NAME %r IN %s I=%d" % (text, where, ino))
            if e.name in names:
                self.say("DUPLICATE NAME %s I=%d" % (child, ino))
            names.add(e.name)
            if e.ino == 1 or e.ino > self.fs.ninodes:
                self.say("I OUT OF RANGE I=%d NAME=%s" % (e.ino, child))
                continue
            target = self.inodes.get(e.ino)
            if target is None:
                self.say("UNALLOCATED I=%d NAME=%s" % (e.ino, child))
                continue
            if target.type == IFDIR:
                if e.ino in self.parent:
                    self.say("%s I=%d IS AN EXTRANEOUS HARD LINK TO A DIRECTORY" % (child, e.ino))
                else:
                    self.parent[e.ino] = ino
                    below.append((e.ino, child))
            self.refs[e.ino] = self.refs.get(e.ino, 0) + 1
        return below

    # phase 4
    def links(self):
        if ROOTINO not in self.parent:
            return
        for ino, ip in sorted(self.inodes.items()):
            count = self.refs.get(ino, 0)
            if not count:
                if ip.type != IFDIR:
                    self.say("UNREF FILE I=%d" % ino)
            elif ip.nlink != count:
                self.say("LINK COUNT I=%d COUNT %d SHOULD BE %d" % (ino, ip.nlink, count))

    # phase 5
    def free_blocks(self):
        fs, sb = self.fs, self.fs.sb
        free, chain = set(), set()
        nfree, blocks = sb.nfree, list(sb.free)
        broken = False
        while nfree:
            if not 0 < nfree <= NICFREE:
                self.say("BAD FREEBLK COUNT %d" % nfree)
                broken = True
                break
            for i in range(nfree - 1, -1, -1):
                bno = blocks[i]
                if bno == 0 and i == 0:
                    break
                if not sb.isize <= bno < sb.fsize:
                    self.say("BAD BLOCK %d IN FREE LIST" % bno)
                    broken = True
                elif bno in free:
                    self.say("DUP BLOCK %d IN FREE LIST" % bno)
                elif bno in self.owner:
                    self.say("DUP BLOCK %d IN FREE LIST (in use by I=%d)" % (bno, self.owner[bno]))
                    free.add(bno)
                else:
                    free.add(bno)
            link = blocks[0]
            if link == 0:
                break
            if not sb.isize <= link < sb.fsize or link in chain:
                broken = True
                if link in chain:
                    self.say("BAD FREE LIST: loop at block %d" % link)
                break
            chain.add(link)
            buf = fs._block(link)
            nfree = fs.codec.get16(buf, 0, True)
            blocks = [fs.codec.get32(buf, 2 + 4 * i) for i in range(NICFREE)]
        total = sb.fsize - sb.isize
        missing = total - len(self.owner.keys() | free)
        if missing:
            self.say("BLK(S) MISSING: %d" % missing)
        if sb.tfree != len(free) and not broken:
            self.say("FREE BLK COUNT WRONG IN SUPERBLOCK: %d, counted %d" % (sb.tfree, len(free)))

    def free_inodes(self):
        fs, sb = self.fs, self.fs.sb
        if not 0 <= sb.ninode <= NICINOD:
            self.say("BAD FREE INODE COUNT %d" % sb.ninode)
        else:
            for ino in sb.inode[:sb.ninode]:
                if not 1 <= ino <= fs.ninodes:
                    self.say("I=%d OUT OF RANGE IN IFREE LIST" % ino)
                elif ino in self.inodes:
                    self.say("ALLOCATED INODE IN IFREE LIST I=%d" % ino)
        count = fs.ninodes - len(self.inodes) - bool(fs.iget(1).mode)      # mkfs allocates inode 1
        if sb.tinode != count:
            self.say("FREE INODE COUNT WRONG IN SUPERBLOCK: %d, counted %d" % (sb.tinode, count))


# ------------------------------------------------------------------------------------------- manifests, host trees

def parse_time(text):
    """seconds since 1970, or YYYY-MM-DD[THH:MM[:SS]] in UTC"""
    if text.isdigit():
        return check_time(int(text))
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return check_time(calendar.timegm(time.strptime(text, fmt)))
        except ValueError:
            pass
    raise Invalid("bad time %r" % text)


MANIFEST_KEYS = {"d": "mode uid gid time flags", "f": "mode uid gid time flags source",
                 "c": "mode uid gid time flags major minor", "b": "mode uid gid time flags major minor",
                 "s": "mode uid gid time flags target", "l": "target"}


def read_manifest(path):
    """-> [(line number, type, path, {key: value})] of a manifest file"""
    out = []
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        for number, line in enumerate(f, 1):
            try:
                words = shlex.split(line, comments=True)
                if not words:
                    continue
                kind, name, keys = words[0], words[1], dict(w.split("=", 1) for w in words[2:])
                if kind not in MANIFEST_KEYS:
                    raise ValueError("unknown type %r" % kind)
                unknown = set(keys) - set(MANIFEST_KEYS[kind].split())
                if unknown:
                    raise ValueError("unknown key %s" % ", ".join(sorted(unknown)))
                need = {"c": ("major", "minor"), "b": ("major", "minor"), "s": ("target",), "l": ("target",),
                        "f": ("source",)}.get(kind, ())
                if any(k not in keys for k in need):
                    raise ValueError("type %s needs %s" % (kind, " and ".join(need)))
                if not name.startswith("/"):
                    raise ValueError("path %r is not absolute" % name)
                for key, base in (("mode", 8), ("uid", 10), ("gid", 10), ("major", 10), ("minor", 10), ("flags", 0)):
                    if key in keys:
                        keys[key] = int(keys[key], base)
                if "time" in keys:
                    keys["time"] = parse_time(keys["time"])
            except (ValueError, IndexError, FsError) as e:
                raise Invalid("%s:%d: %s" % (path, number, e))
            out.append((number, kind, name, keys))
    return out


def apply_manifest(fs, path):
    """put the files of a manifest into the file system; sources are relative to the manifest"""
    base = os.path.dirname(os.path.abspath(path))
    default = fs.time
    directories = []            # their times are set last: adding an entry changes them
    for number, kind, name, keys in read_manifest(path):
        fs.time = keys.get("time", default)
        mode = keys.get("mode", {"d": 0o755, "s": 0o777}.get(kind, 0o644))
        uid, gid = keys.get("uid", 0), keys.get("gid", 0)
        try:
            if kind == "l":
                fs.link(keys["target"], name)
                continue
            if kind == "d" and fs.exists(name):
                if fs.stat(name).type != IFDIR:
                    raise Exists("%s: exists and is no directory" % name)
                fs.chmod(name, mode)
                fs.chown(name, uid, gid)
            elif kind == "d":
                fs.mkdir(name, mode, uid, gid)
            elif kind == "f":
                with open(os.path.join(base, keys["source"]), "rb") as f:
                    fs.create(name, f.read(), mode, uid, gid)
            elif kind == "s":
                fs.symlink(keys["target"], name, mode, uid, gid)
            else:
                fs.mknod(name, kind, keys["major"], keys["minor"], mode, uid, gid)
            if "flags" in keys:
                fs.chflags(name, keys["flags"], follow=False)
            if kind == "d":
                directories.append((name, fs.time))
            else:
                fs.set_times(name, fs.time)
        except (FsError, OSError) as e:
            raise type(e)("%s:%d: %s" % (path, number, e))
    for name, when in directories:
        fs.set_times(name, when)
    fs.time = default


def put_tree(fs, source, dest="/"):
    """copy a host directory: files, directories, symbolic and hard links, device nodes; owner 0, the mode of the host
    file, the time of the file system object (fs.time)"""
    links = {}
    directories = []

    def walk(host, target):
        for name in sorted(os.listdir(host)):
            h, t = os.path.join(host, name), target.rstrip("/") + "/" + name
            st = os.lstat(h)
            mode = st.st_mode & 0o7777
            kind = st.st_mode & IFMT
            if kind == IFDIR:
                if not fs.exists(t):
                    fs.mkdir(t, mode, 0, 0)
                    directories.append(t)
                elif fs.stat(t).type != IFDIR:
                    raise Exists("%s: exists and is no directory" % t)
                walk(h, t)
                continue
            key = (st.st_dev, st.st_ino)
            if st.st_nlink > 1 and key in links:
                fs.link(links[key], t)
                continue
            links[key] = t
            if kind == IFREG:
                with open(h, "rb") as f:
                    fs.create(t, f.read(), mode, 0, 0)
            elif kind == IFLNK:
                fs.symlink(os.readlink(h), t, 0o777, 0, 0)
            elif kind in (IFCHR, IFBLK):
                fs.mknod(t, "c" if kind == IFCHR else "b", os.major(st.st_rdev), os.minor(st.st_rdev), mode, 0, 0)
            else:
                raise Invalid("%s: cannot put a socket or fifo" % h)

    walk(source, dest)
    for t in directories:
        fs.set_times(t, fs.time)


# ------------------------------------------------------------------------------------------------------- command

def number(text):
    factor = {"k": 1024, "K": 1024, "m": 1 << 20, "M": 1 << 20}.get(text[-1:], 1)
    value = int(text[:-1] if factor > 1 else text, 0) * factor
    if value < 0:
        raise ValueError(text)
    return value


def listing(fs, name, ip):
    mode = ip.mode
    text = TYPES.get(mode & IFMT, "?")
    for shift, special, letter in ((6, 0o4000, "s"), (3, 0o2000, "s"), (0, 0o1000, "t")):
        bits = mode >> shift & 7
        x = "x" if bits & 1 else "-"
        if mode & special:
            x = letter if bits & 1 else letter.upper()
        text += ("r" if bits & 4 else "-") + ("w" if bits & 2 else "-") + x
    size = "%d, %d" % fs.rdev(ip) if ip.type in (IFCHR, IFBLK) else str(ip.size)
    when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(ip.mtime))
    line = "%5d %s %2d %5d %5d %9s %s %s" % (ip.number, text, ip.nlink, ip.uid, ip.gid, size, when, name)
    if ip.type == IFLNK:
        line += " -> " + fs._read(ip, 0, ip.size).decode("utf-8", "replace")
    if ip.flags:
        line += " flags=0x%x" % ip.flags
    return line


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--offset", type=number, default=0, help="byte position of the file system in the image")
    common.add_argument("--size", type=number, help="bytes of the image that belong to the file system")
    common.add_argument("--pdp", action="store_true", help="PDP-11 byte order (reading and checking only)")
    common.add_argument("--time", type=parse_time, default=DEFAULT_TIME,
                        help="time given to what is written (default 1995-06-08)")
    p = argparse.ArgumentParser(prog="fs211.py", description="2.11BSD file systems in image files")
    sub = p.add_subparsers(dest="command", required=True)

    def cmd(name, help_, writes=False):
        q = sub.add_parser(name, parents=[common], help=help_)
        q.set_defaults(writes=writes)
        q.add_argument("image")
        return q

    q = cmd("mkfs", "make a file system", True)
    q.add_argument("blocks", type=int, help="size in 1 KB blocks")
    g = q.add_mutually_exclusive_group()
    g.add_argument("-i", type=int, default=4096, dest="bytes_per_inode", help="bytes per inode (default 4096)")
    g.add_argument("--inodes", type=int, help="number of inodes, rounded down to a multiple of 16")
    q.add_argument("-m", type=int, default=2, dest="gap", help="free list interleave gap (default 2)")
    q.add_argument("-n", type=int, default=100, dest="modulus", help="free list interleave modulus (default 100)")
    q.add_argument("--clean", action="store_true", help="set the clean flag (PL500 mkfs leaves it off)")
    q = cmd("ls", "list a directory or file")
    q.add_argument("path", nargs="?", default="/")
    q.add_argument("-R", action="store_true", dest="recursive")
    q = cmd("cat", "write a file to standard output")
    q.add_argument("path")
    q = cmd("get", "copy a file or tree to the host")
    q.add_argument("path")
    q.add_argument("hostfile")
    q = cmd("put", "copy a host file into the image", True)
    q.add_argument("hostfile")
    q.add_argument("path")
    q.add_argument("--mode", type=lambda s: int(s, 8))
    q.add_argument("--uid", type=int, default=0)
    q.add_argument("--gid", type=int)
    q = cmd("putdir", "copy a host tree, or the files of a manifest", True)
    q.add_argument("source", help="a directory, or with --manifest a manifest file")
    q.add_argument("path", nargs="?", default="/")
    q.add_argument("--manifest", action="store_true")
    q = cmd("mkdir", "make a directory", True)
    q.add_argument("path")
    q.add_argument("--mode", type=lambda s: int(s, 8), default=0o755)
    q = cmd("mknod", "make a device node", True)
    q.add_argument("path")
    q.add_argument("type", choices=("c", "b"))
    q.add_argument("major", type=int)
    q.add_argument("minor", type=int)
    q.add_argument("--mode", type=lambda s: int(s, 8), default=0o644)
    q = cmd("ln", "hard link", True)
    q.add_argument("old")
    q.add_argument("new")
    q = cmd("symlink", "symbolic link", True)
    q.add_argument("target")
    q.add_argument("path")
    q = cmd("mv", "rename", True)
    q.add_argument("old")
    q.add_argument("new")
    q = cmd("rm", "remove a file or an empty directory", True)
    q.add_argument("path")
    q.add_argument("-r", action="store_true", dest="recursive")
    q = cmd("chmod", "change the mode", True)
    q.add_argument("mode", type=lambda s: int(s, 8))
    q.add_argument("path")
    q = cmd("chown", "change owner and group: UID[:GID] or :GID", True)
    q.add_argument("owner")
    q.add_argument("path")
    q = cmd("chflags", "set the flags", True)
    q.add_argument("flags", type=lambda s: int(s, 0))
    q.add_argument("path")
    q = cmd("utime", "set access and modification time", True)
    q.add_argument("when", type=parse_time)
    q.add_argument("path")
    cmd("df", "free blocks and inodes")
    cmd("check", "check for damage; status 1 when there is any")
    return p


def get(fs, path, target):
    ip = fs.stat(path, follow=True)
    if ip.type == IFDIR:
        os.mkdir(target)
        for name in sorted(fs.listdir(path)):
            p = path.rstrip("/") + "/" + name
            child = fs.stat(p)
            if child.type == IFLNK:
                os.symlink(fs.readlink(p), os.path.join(target, name))
            elif child.type in (IFDIR, IFREG):
                get(fs, p, os.path.join(target, name))
            else:
                print("%s: special file left out" % p, file=sys.stderr)
    else:
        data = fs.read(path)
        with open(target, "wb") as f:
            f.write(data)


def command(args):
    """-> exit status"""
    if args.writes and args.pdp:
        raise Invalid("--pdp is for reading and checking only")
    if args.command == "mkfs":
        if args.inodes is not None and args.inodes < INOPB:
            raise Invalid("--inodes: at least %d" % INOPB)
        with FileSystem.mkfs(args.image, args.blocks, args.bytes_per_inode, args.gap, args.modulus, args.offset,
                             args.size, when=args.time, clean=args.clean, inodes=args.inodes) as fs:
            d = fs.df()
            print("%d blocks, %d inodes, %d blocks free" % (fs.sb.fsize, d["inodes"], d["free"]))
        return 0
    if args.command == "check":
        with open(args.image, "rb") as f:
            messages = FileSystem(f, args.offset, args.size, args.pdp).check()
        for m in messages:
            print(m)
        return 1 if messages else 0
    with FileSystem.open(args.image, args.writes, args.offset, args.size, args.pdp, args.time) as fs:
        c = args.command
        if c == "ls":
            ip = fs.stat(args.path, follow=True)
            if ip.type != IFDIR:
                print(listing(fs, args.path, fs.stat(args.path)))
            elif args.recursive:
                for p, i in fs.walk(args.path):
                    print(listing(fs, p, i))
            else:
                for name in sorted(n for n, _ in fs.iterate(args.path)):
                    print(listing(fs, name, fs.stat(args.path.rstrip("/") + "/" + name)))
        elif c == "cat":
            sys.stdout.buffer.write(fs.read(args.path))
            sys.stdout.flush()
        elif c == "get":
            get(fs, args.path, args.hostfile)
        elif c == "put":
            with open(args.hostfile, "rb") as f:
                data = f.read()
            mode = args.mode if args.mode is not None else os.stat(args.hostfile).st_mode & 0o7777
            path = args.path
            if fs.exists(path, follow=True) and fs.stat(path, follow=True).type == IFDIR:
                path = path.rstrip("/") + "/" + os.path.basename(args.hostfile)
            if fs.exists(path, follow=True):
                fs.replace(path, data)
            else:
                fs.create(path, data, mode, args.uid, args.gid)
        elif c == "putdir":
            if args.manifest:
                if args.path != "/":
                    raise Invalid("a manifest names its own paths")
                apply_manifest(fs, args.source)
            else:
                put_tree(fs, args.source, args.path)
        elif c == "mkdir":
            fs.mkdir(args.path, args.mode)
        elif c == "mknod":
            fs.mknod(args.path, args.type, args.major, args.minor, args.mode)
        elif c == "ln":
            fs.link(args.old, args.new)
        elif c == "symlink":
            fs.symlink(args.target, args.path)
        elif c == "mv":
            fs.rename(args.old, args.new)
        elif c == "rm":
            if args.recursive:
                fs.remove_tree(args.path)
            elif fs.stat(args.path).type == IFDIR:
                fs.rmdir(args.path)
            else:
                fs.unlink(args.path)
        elif c == "chmod":
            fs.chmod(args.path, args.mode)
        elif c == "chown":
            uid, _, gid = args.owner.partition(":")
            fs.chown(args.path, int(uid) if uid else None, int(gid) if gid else None)
        elif c == "chflags":
            fs.chflags(args.path, args.flags)
        elif c == "utime":
            fs.utime(args.path, args.when)
        elif c == "df":
            d = fs.df()
            print("blocks %(blocks)d used %(used)d free %(free)d" % d)
            print("inodes %(inodes)d used %(iused)d free %(ifree)d" % d)
    return 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return command(args)
    except (FsError, OSError, ValueError) as e:
        print("fs211: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
