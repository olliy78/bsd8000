"""Seed object or archive (MUTOS: 12-byte symbols, names of 8 characters) -> the format of BSD 8000
(doc/object_format.md, "Seed files"), for crt0.o, libc.a and the objects of the seed as.  Temporary until M1.6.

  python3 -I tools/objconv.py [-n OLD=FULL] [-m TABLE] IN OUT

The names stay.  A name longer than 8 characters that a program needs from the seed library is given in the table
(-m FILE with lines "old full", "#" starts a comment; or -n); an external symbol OLD gets the name FULL.  A missing
entry shows as an undefined symbol at link time.  An archive gets a table of contents, so it needs no ranlib."""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aout     # noqa: E402


def read_table(path):
    """-> {old name: full name}"""
    table = {}
    with open(path) as f:
        for number, line in enumerate(f, 1):
            fields = line.split("#", 1)[0].split()
            if not fields:
                continue
            if len(fields) != 2:
                raise aout.FormatError("%s:%d: not two names" % (path, number))
            table[fields[0]] = fields[1]
    return table


def check_table(table):
    for old, full in table.items():
        if len(old) != 8 or full[:8] != old or len(full) <= 8:
            raise aout.FormatError("table entry %s %s: the old name is the first 8 characters of the full one" % (old, full))


def is_new(data):
    """is the object in the new format already (it has a string table)?  An object without symbols looks the same
    in both formats and is converted like a seed one."""
    try:
        return bool(aout.read(data).strtab)
    except aout.FormatError:
        return False


def convert_object(data, names=None):
    """the bytes of a seed object or program -> the bytes in the new format"""
    o = aout.read(data, seed=True)
    for s in o.symbols:
        if names and s.type & aout.N_EXT:
            s.name = names.get(s.name, s.name)
        s.ovly = 0              # the unused byte of the seed symbol
    o.strtab = None if o.symbols or o.flag & 1 else True
    return aout.write(o)


def convert_archive(data, names=None):
    """a seed archive -> a new one with a table of contents"""
    members = []
    for m in aout.read_archive(data):
        # an archive of the seed `ar` may hold objects of the new `as`: those are left as they are
        body = convert_object(m.data, names) if m.data[:1] == b"\xe8" and not is_new(m.data) else m.data
        members.append(aout.Member(m.name, body, m.date, m.uid, m.gid, m.mode))
    return aout.write_archive(members, ranlib=True)


def convert(data, names=None):
    check_table(names or {})
    if data.startswith(aout.SEED_ARMAG):
        return convert_archive(data, names)
    if data.startswith(aout.ARMAG):
        raise aout.FormatError("this archive is in the new format already")
    return convert_object(data, names)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="objconv.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", action="append", default=[], metavar="OLD=FULL")
    ap.add_argument("-m", action="append", default=[], metavar="TABLE")
    ap.add_argument("input")
    ap.add_argument("output")
    a = ap.parse_args(argv)
    try:
        names = {}
        for path in a.m:
            names.update(read_table(path))
        for item in a.n:
            old, _, full = item.partition("=")
            names[old] = full
        with open(a.input, "rb") as f:
            out = convert(f.read(), names)
        with open(a.output, "wb") as f:
            f.write(out)
    except (OSError, aout.FormatError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
