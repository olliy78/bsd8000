"""Put 2.11BSD file systems on a GIDE disk image of the emulator, and set up M8KBOOT to start from it (plan M3.5,
doc/mailbox.md, "Disks").

  python3 -I tools/gide211.py put IMAGE.img.gz UNIT FSIMAGE      FSIMAGE becomes partition a of UNIT (4 to 7)
  python3 -I tools/gide211.py get IMAGE.img.gz UNIT FSIMAGE      partition a of UNIT into a file
  python3 -I tools/gide211.py m8kboot M8KBOOT.COM OUT --first LETTER [--units 4,5]
                                                                 root unit 4, no operator mask

IMAGE is a gzip compressed image of a whole GIDE disk in the layout of the CP/A BIOS (8 drives, one per head);
it is changed in place, so only ever give a copy.  UNIT n is the drive of head n - 3: head 0 keeps CP/A.  LETTER is
the CP/A letter of head 0 on the boot disk (C on the GIDE system disk of the emulator, E on the one of MUTOS-plus).

The boot block of a file system gets the mark that the U880 program demands in sector 1 of the root disk: what it
takes for a V7 super block that ends before its swap area (mutoscpa WURZEL_PRUEFEN)."""
import argparse
import gzip
import struct
import sys

SECTOR = 512
HD_SECTORS = 16000                  # sectors of a unit (mutoscpa, disk type 4)
ASIZE = 11904                       # partition a (sys/z8001/md.h)
UNITS = (4, 5, 6, 7)


def lba(head, sector):
    """sector of the image that holds sector `sector` of the drive on `head`: 63 per track, 16 heads"""
    return ((sector // 32) * 16 + head) * 63 + sector % 32


def head_of(unit):
    if unit not in UNITS:
        raise ValueError("unit %s: a GIDE unit is 4 to 7" % unit)
    return unit - 3


def load(path):
    with gzip.open(path, "rb") as f:
        return bytearray(f.read())


def save(path, image):
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", compresslevel=1, fileobj=raw, mtime=0) as f:
        f.write(image)


def mark():
    """sector 1: s_isize 2, s_fsize 3, s_nfree 0, big-endian"""
    return struct.pack(">HIH", 2, 3, 0).ljust(SECTOR, b"\0")


def write(image, unit, data, first=0, root_mark=True):
    """`data` to the drive of `unit` from sector `first` on; with root_mark, sector 1 gets the mark"""
    head = head_of(unit)
    if len(data) % SECTOR:
        data = data + bytes(SECTOR - len(data) % SECTOR)
    count = len(data) // SECTOR
    if first + count > HD_SECTORS:
        raise ValueError("%d sectors from %d on do not fit on a drive of %d" % (count, first, HD_SECTORS))
    for n in range(count):
        o = lba(head, first + n) * SECTOR
        image[o:o + SECTOR] = data[n * SECTOR:(n + 1) * SECTOR]
    if root_mark:
        o = lba(head, 1) * SECTOR
        image[o:o + SECTOR] = mark()


def read(image, unit, first=0, count=ASIZE):
    head = head_of(unit)
    return b"".join(bytes(image[lba(head, n) * SECTOR:(lba(head, n) + 1) * SECTOR]) for n in range(first, first + count))


def patch_m8kboot(com, first, units=(4,), root=4, autostart=True):
    """the patch block of M8KBOOT.COM (mutoscpa m8kboot.mac): the units as GIDE drives of 16000 sectors, root unit,
    no operator mask.  `first`: CP/A letter of head 0."""
    i = com.find(b"M8KCFG")
    if i < 0 or com.count(b"M8KCFG") != 1:
        raise ValueError("M8KBOOT.COM has no patch block")
    block = bytearray(com[i:i + 128])
    block[35] = 1 if autostart else 0
    for unit in UNITS:
        block[52 + unit - 4] = 0
        block[56 + unit - 4] = 0
    for unit in units:
        block[52 + unit - 4] = ord(first.upper()) - ord("A") + head_of(unit)
        block[56 + unit - 4] = 4
    block[60] = root
    block[127] = -sum(block[:127]) % 256
    return com[:i] + bytes(block) + com[i + 128:]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gide211.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("put", "get"):
        p = sub.add_parser(name)
        p.add_argument("image")
        p.add_argument("unit", type=int)
        p.add_argument("file")
    p = sub.add_parser("m8kboot")
    p.add_argument("com")
    p.add_argument("out")
    p.add_argument("--first", required=True)
    p.add_argument("--units", default="4")
    a = ap.parse_args(argv)
    try:
        if a.command == "put":
            image = load(a.image)
            with open(a.file, "rb") as f:
                data = f.read()
            if len(data) > ASIZE * SECTOR:
                raise ValueError("%s is larger than partition a (%d sectors)" % (a.file, ASIZE))
            write(image, a.unit, data)
            save(a.image, image)
        elif a.command == "get":
            with open(a.file, "wb") as f:
                f.write(read(load(a.image), a.unit))
        else:
            with open(a.com, "rb") as f:
                com = f.read()
            with open(a.out, "wb") as f:
                f.write(patch_m8kboot(com, a.first, [int(u) for u in a.units.split(",")]))
    except (OSError, ValueError) as e:
        print("gide211: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
