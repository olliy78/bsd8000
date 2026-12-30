# The file system and its host tool (plan M3.1)

`tools/fs211.py` creates, fills, reads and checks 2.11BSD file systems in image files.  Marking: *measured* = printed by
a program built with our tool chain or compared with the programs of PL500 under `m8krun`; *read* = taken from the
sources; *assumed* = not checked.

## 1. On-disk format

1,024 byte blocks, big-endian 16 and 32 bit values (the Z8001 stores a `long` high byte first).  Structures are aligned
to 2 bytes, as on the PDP-11.  The sizes and offsets below are *measured*: `tests/data/fs211/offsets.c`, checked by
`tests/test_fs211_offsets.py`.

| Block | Contents |
|---|---|
| 0 | boot block; the tool never writes it |
| 1 | super block |
| 2 .. `fs_isize`-1 | i-list, 16 inodes of 64 bytes per block; inode `n` is number `(n+31)%16` of block `(n+31)/16` |
| `fs_isize` .. `fs_fsize`-1 | data, indirect blocks, blocks of the free list |

**Super block** (`struct fs`, 446 bytes, the rest of the block is 0):

| Offset | Field | Offset | Field |
|---|---|---|---|
| 0 | `fs_isize` u16 | 418 | `fs_tfree` 32 |
| 2 | `fs_fsize` 32 | 422 | `fs_tinode` u16 |
| 6 | `fs_nfree` 16 | 424 | `fs_step` 16 (mkfs `-m`) |
| 8 | `fs_free[50]` 32 | 426 | `fs_cyl` 16 (mkfs `-n`) |
| 208 | `fs_ninode` 16 | 428 | `fs_fsmnt[12]` |
| 210 | `fs_inode[100]` u16 | 440 | `fs_lasti` u16 |
| 410 | `fs_flock`, `fs_fmod`, `fs_ilock`, `fs_ronly` | 442 | `fs_nbehind` u16 |
| 414 | `fs_time` 32 | 444 | `fs_flags` u16 (`MNT_CLEAN` 0x2000, `MNT_WASCLEAN` 0x4000) |

**Free block list** (`struct fblk`, 202 bytes: `df_nfree` 16 at 0, `df_free[50]` 32 at 2).  The super block holds up to
50 numbers, taken from the end; `fs_free[0]` is the block that holds the next 50 (it is free itself and handed out
after them); a number 0 ends the list.

**Inode** (`struct dinode`, 64 bytes): mode 0, nlink 2, uid 4, gid 6 (u16), size 8 (32), `di_addr[7]` 12 (32 bit block
numbers: 4 direct, single, double, triple indirect with 256 numbers each), 10 reserved bytes 40, flags 50 (u16), atime
52, mtime 56, ctime 60.  A device has its number as a 16 bit value at offset 14 (`i_dummy`, `i_rdev`).  Symbolic links
keep their target in data blocks.  Inode 0 does not exist, inode 1 is an empty regular file made by mkfs, 2 is the
root.

**Directory:** records of `d_ino` (u16), `d_reclen` (u16), `d_namlen` (u16), the name (1 to 63 bytes of 7 bit, NUL
padded to a multiple of 4).  Records do not cross 512 byte chunks; a removed record is added to the one before it, the
first of a chunk keeps `d_ino` 0.

**PDP-11 byte order** (`--pdp`): 16 bit values little-endian, 32 bit values high word first.  *Read*; no image of a real
PDP-11 system has been checked.

## 2. The tool

```
python3 -I tools/fs211.py mkfs IMAGE BLOCKS [-i BYTES | --inodes N] [-m GAP] [-n MODULUS] [--clean]
python3 -I tools/fs211.py ls IMAGE [PATH] [-R]          cat IMAGE PATH            get IMAGE PATH HOSTFILE
python3 -I tools/fs211.py put IMAGE HOSTFILE PATH [--mode OCTAL] [--uid N] [--gid N]
python3 -I tools/fs211.py putdir IMAGE DIRECTORY [PATH]         putdir --manifest IMAGE FILE
python3 -I tools/fs211.py mkdir IMAGE PATH    mknod IMAGE PATH c|b MAJOR MINOR    ln IMAGE OLD NEW
python3 -I tools/fs211.py symlink IMAGE TARGET PATH    mv IMAGE OLD NEW    rm IMAGE PATH [-r]
python3 -I tools/fs211.py chmod IMAGE OCTAL PATH    chown IMAGE UID[:GID] PATH    chflags IMAGE FLAGS PATH
python3 -I tools/fs211.py utime IMAGE TIME PATH     df IMAGE      check IMAGE
```

All commands take `--offset BYTES`, `--size BYTES` (the partition inside the image; `K`, `M` allowed), `--time T` (time
given to everything written; seconds or `YYYY-MM-DD[THH:MM[:SS]]` UTC; default 802671684 = 1995-06-08, the time of the
standalone mkfs) and `--pdp` (reading and checking only).  Exit status 0; 1 when `check` finds damage; 2 for an error.

* **Deterministic:** the same calls on the same image give the same bytes.
* **Atomic:** each operation writes all its blocks or none; a full disk or a lack of inodes leaves the image as before.
  `putdir` consists of many operations and stops at the first that fails.
* `put` over an existing file keeps its mode and owner.  `putdir` of a host tree takes modes, hard and symbolic links
  and device numbers from the host, owner 0 and the time of `--time`.
* As a module: class `FileSystem` (`mkfs`, `open`, `namei`, `stat`, `iterate`, `walk`, `read`, `create`, `write`, ...).

### Manifest

One file per line: `TYPE PATH [key=value ...]`, words quoted as in the shell, `#` starts a comment.  Paths are
absolute; the parent directory must be there already.

| Type | Meaning | Keys (needed ones in bold) |
|---|---|---|
| `d` | directory; an existing one gets the attributes | mode uid gid time flags |
| `f` | regular file | **source** (host file, relative to the manifest) mode uid gid time flags |
| `c`, `b` | character or block device | **major minor** mode uid gid time flags |
| `s` | symbolic link | **target** mode uid gid time flags |
| `l` | hard link | **target** (a path in the image) |

`mode` is octal (default 755 for `d`, 777 for `s`, else 644); `uid`, `gid` default 0; `time` sets atime, mtime and ctime
(default `--time`).

```
d /dev
c /dev/console major=0 minor=0 mode=622
f /etc/init source=obj/init mode=700 time=1987-01-02
```

### check

One line per finding, nothing written, no repair.  It covers what phases 1 to 5 of fsck look at: super block sizes and
counts, bad and duplicate blocks, sizes against block addresses, partially allocated inodes and unknown types,
directory records, "." and "..", entries to unallocated or impossible inodes, hard links to directories, unreferenced
files and directories, link counts, the free block list (bad, duplicate, in use, missing blocks, `fs_tfree`) and the
free inode list and count.

## 3. Comparison with PL500

The programs are compiled from the **unchanged** sources with our tool chain and run under `m8krun --abi bsd` on image
files (`tests/test_fs211_pl500.py`).  All *measured*.

* **mkfs:** for the same size, `-i`, `-m`, `-n` and time the image is byte for byte ours.  The one difference: PL500's
  mkfs writes into a new file only up to the last block it uses, so its file is shorter; the tests pad it with zeros.
* **fsck:** finds our images clean, writes nothing and counts the same files, used and free blocks.  It finds every
  damage of `tests/fs211util.py` except a wrong `fs_tinode`, which it prints only with `-d`.
  It asks "file is not a block or character device; OK?" for a plain file; `-n` answers no to that too, so the test runs
  `fsck -f` with `y` for this question and `n` for all others.  `/etc/fstab` must exist.  No source change.
* **icheck, ncheck** agree with `df` and `walk`.  **dumpfs** is not part of PL500.

Differences of `check` from fsck:

* a wrong `fs_tinode` is reported (above);
* an indirect block with entries beyond the size is reported also when the size is an exact multiple of 1 KB, where
  fsck looks at one entry too many and finds nothing;
* duplicate names in one directory are reported; fsck does not look for them;
* one line per finding, without fsck's follow-up findings of its repairs.

Differences of the tool from the kernel:

* **The last inode is not used.**  `dircheck` of fsck requires `d_ino < imax`, where `imax` is the highest inode number:
  an entry for the last inode counts as "DIRECTORY CORRUPTED" and fsck would remove the chunk.  The kernel's `ialloc`
  does hand that inode out (*read*).  The tool never does; `check` reports it like fsck.
* The free inode list in the super block is emptied by every change (it is a cache; the kernel fills it by scanning).
* The lowest free inode is taken; `fs_time` is set by mkfs only.
* mkfs leaves the clean flag off as PL500 does (`--clean` sets it); other changes leave the flag as it is.

## 4. Found in PL500 (not changed here)

* `fsck`: the off-by-one of `dircheck` above.
* `dcheck` calls `pass1` in both of its loops and never `pass2`, so it reports no wrong link count.
* `dcheck`'s `readdir` reads a block only while `lblkno(loc)` is 0: beyond the first block of a directory it shows the
  first one again (*read*).

## 5. Open points

* No image of a PDP-11 2.11BSD was at hand: `--pdp` is tested against images of this tool only.
* No kernel has mounted an image yet (M3.5).
* No disk labels or partition tables: the place of a file system is given with `--offset` and `--size`.
* DiskTool support is M4.6.
