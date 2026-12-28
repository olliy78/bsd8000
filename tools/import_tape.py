#!/usr/bin/env python3
"""Unpack the sources of a 2.11BSD distribution tape (SIMH TAP format).

usage: import_tape.py PL500.tap.bz2 DESTDIR

Writes usr/src (tape file 8), usr/src/sys (file 7), usr/include (from file 6),
VERSION (from the root dump, file 5) and the link sys -> usr/src/sys that /sys
is on a running system.  Paths in EXCLUDE are left out, see
doc/import_pl500.md for the reasons.
"""
import bz2
import hashlib
import io
import os
import struct
import sys
import tarfile

SHA256 = "198e8ca3d1e76ee17ea28b63040488ce9bec3c9157233ffc6272eae7fd19eaf9"

EXCLUDE = (
    "usr/src/new/rcs",
    "usr/src/local/ddd",
    "usr/src/games/pdp/zork",
    "usr/src/new/m11/m11.x",
    "usr/src/sys/pdp/enable34.c",
    "usr/src/sys/pdp/enable34.h",
    "usr/src/sys/pdp/mch_iopage.h",
)


def tape_files(data):
    """Return the tape files of a SIMH TAP image as byte strings."""
    files, records, pos = [], [], 0
    while pos < len(data):
        (length,) = struct.unpack_from("<I", data, pos)
        pos += 4
        if length == 0xFFFFFFFF:
            break
        if length == 0:
            if not records:         # two tape marks: end of tape
                break
            files.append(b"".join(records))
            records = []
            continue
        if length >> 24:
            raise ValueError("bad record length at %d" % (pos - 4))
        records.append(data[pos:pos + length])
        pos += length + (length & 1)
        if struct.unpack_from("<I", data, pos)[0] != length:
            raise ValueError("record trailer mismatch at %d" % pos)
        pos += 4
    return files


def excluded(path):
    return any(path == e or path.startswith(e + "/") for e in EXCLUDE)


def unpack(blob, dest, prefix, only=None):
    """Unpack a tar archive below dest/prefix; return (written, left out)."""
    written = skipped = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:",
                      encoding="latin-1") as tar:
        for m in tar:
            name = os.path.normpath(m.name)
            if only and name != only and not name.startswith(only + "/"):
                continue
            if name.startswith(("/", "..")):
                raise ValueError("unsafe path " + name)
            path = os.path.join(prefix, name)
            target = os.path.join(dest, path)
            if m.isdir():
                continue
            if excluded(path):
                skipped += 1
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if m.issym():
                os.symlink(m.linkname, target)
            elif m.isfile() or m.islnk():
                with open(target, "xb") as f:
                    f.write(tar.extractfile(m).read())
                os.chmod(target, 0o755 if m.mode & 0o100 else 0o644)
            else:
                raise ValueError("unexpected member type: " + name)
            written += 1
    return written, skipped


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        packed = f.read()
    if hashlib.sha256(packed).hexdigest() != SHA256:
        sys.exit("checksum mismatch: not the PL500 tape")
    dest = sys.argv[2]
    files = tape_files(bz2.decompress(packed))
    if len(files) != 9:
        sys.exit("expected 9 tape files, found %d" % len(files))
    print("usr/include", unpack(files[6], dest, "usr", "include"))
    print("usr/src/sys", unpack(files[7], dest, "usr/src"))
    print("usr/src", unpack(files[8], dest, "usr/src"))
    # /VERSION is shorter than a few blocks and contiguous in the root dump
    start = files[5].index(b"Current Patch Level: ")
    with open(os.path.join(dest, "VERSION"), "xb") as f:
        f.write(files[5][start:files[5].index(b"\0", start)])
    os.symlink("usr/src/sys", os.path.join(dest, "sys"))


if __name__ == "__main__":
    main()
