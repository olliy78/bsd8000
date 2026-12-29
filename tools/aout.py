"""Object, program and archive files of BSD 8000 (doc/object_format.md): reader, writer and checker for the host.

  python3 -I tools/aout.py [--seed] FILE...    list objects, programs and archives (--seed: 12-byte symbols)
  python3 -I tools/aout.py --check FILE...     check the consistency; exit status 1 if something is wrong

Two formats of an object: the new one (2.11BSD: 8-byte symbols and a string table) and the seed one of the MUTOS tools
(12-byte symbols with names of 8 characters).  They cannot be told apart by the file, so the caller says which one it
means.  Archives can: the seed ones start with 0177545, the new ones with "!<arch>\\n"."""
import argparse
import dataclasses
import struct
import sys

A_MAGIC1, A_MAGIC2, A_MAGIC3, A_MAGIC4, A_MAGIC5, A_MAGIC6 = 0xE807, 0xE810, 0xE811, 0xE805, 0xE830, 0xE831
MAGICS = (A_MAGIC1, A_MAGIC2, A_MAGIC3, A_MAGIC4, A_MAGIC5, A_MAGIC6)
OVERLAID = (A_MAGIC5, A_MAGIC6)
NOVL = 15
NAMESIZE = 32                   # longest name, the "_" of C included

N_UNDF, N_ABS, N_TEXT, N_DATA, N_BSS, N_REG, N_SN, N_FN, N_EXT, N_TYPE = 0, 1, 2, 3, 4, 0x14, 0x1e, 0x1f, 0x20, 0x1f
# relocation word: bit 0 relative to the pc, bits 1-3 the segment, bits 4-15 the symbol
R_PCREL, R_ABS, R_TEXT, R_DATA, R_BSS, R_EXT, R_SEG = 1, 0, 2, 4, 6, 8, 0xe
MAXSYMS = 4096                  # symbols an external relocation word can name

ARMAG = b"!<arch>\n"
SEED_ARMAG = b"\xff\x65"        # 0177545
AR_HDR = 60
SEED_HDR = 26
SYMDEF = "__.SYMDEF"


class FormatError(Exception):
    pass


@dataclasses.dataclass
class Symbol:
    name: str
    type: int
    value: int = 0
    ovly: int = 0               # seed format: the unused byte


@dataclasses.dataclass
class Object:
    magic: int = A_MAGIC1
    text: bytes = b""
    data: bytes = b""
    bss: int = 0
    entry: int = 0
    unused: int = 0
    flag: int = 0               # bit 0: no relocation
    trel: list = None           # one word per text word; None without relocation
    drel: list = None
    symbols: list = dataclasses.field(default_factory=list)
    overlays: list = None       # [bytes] of the NOVL overlays (E830, E831)
    max_ovl: int = 0
    strtab: bool = None         # a string table follows the symbols; None: exactly when there are symbols

    def symbol(self, name):
        for s in self.symbols:
            if s.name == name:
                return s
        return None


def words(data):
    return list(struct.unpack(">%dH" % (len(data) // 2), data[:len(data) // 2 * 2]))


def pack_words(values):
    return struct.pack(">%dH" % len(values), *[v & 0xffff for v in values])


def reloc(segment, symbol=0, pcrel=False):
    """a relocation word"""
    return symbol << 4 | segment | (R_PCREL if pcrel else 0)


def _name(raw):
    return raw.decode("latin-1")


def read(data, seed=False):
    """the bytes of an object or program -> Object; FormatError when it cannot be read"""
    if len(data) < 16:
        raise FormatError("shorter than a header")
    magic, tsize, dsize, bss, syms, entry, unused, flag = struct.unpack(">8H", data[:16])
    if magic not in MAGICS:
        raise FormatError("bad magic number %04x" % magic)
    o = Object(magic=magic, bss=bss, entry=entry, unused=unused, flag=flag)
    at = 16

    def take(n, what):
        nonlocal at
        if at + n > len(data):
            raise FormatError("file ends in the %s" % what)
        at += n
        return data[at - n:at]

    sizes = []
    if magic in OVERLAID and not seed:
        head = struct.unpack(">16H", take(32, "overlay header"))
        o.max_ovl, sizes = head[0], head[1:]
    o.text = take(tsize, "text")
    if sizes:
        o.overlays = [take(n, "overlays") for n in sizes]
    o.data = take(dsize, "data")
    if not flag & 1:
        o.trel = words(take(tsize + sum(sizes), "relocation of the text"))
        o.drel = words(take(dsize, "relocation of the data"))
    table = take(syms, "symbols")
    size = 12 if seed else 8
    if syms % size:
        raise FormatError("size of the symbol table is no multiple of %d" % size)
    if seed:
        for k in range(0, syms, 12):
            name, kind, pad, value = struct.unpack(">8sBBH", table[k:k + 12])
            o.symbols.append(Symbol(_name(name.split(b"\0")[0]), kind, value, pad))
        if at != len(data):
            raise FormatError("%d bytes after the symbols" % (len(data) - at))
        return o
    strings = data[at:]
    o.strtab = bool(strings)
    if strings:
        if len(strings) < 4 or struct.unpack(">I", strings[:4])[0] != len(strings):
            raise FormatError("length of the string table does not match the file")
    elif syms:
        raise FormatError("no string table")
    for k in range(0, syms, 8):
        strx, kind, ovly, value = struct.unpack(">IBBH", table[k:k + 8])
        name = ""
        if strx:
            if not 4 <= strx < len(strings):
                raise FormatError("symbol %d: string offset %d outside the table" % (k // 8, strx))
            end = strings.find(b"\0", strx)
            if end < 0:
                raise FormatError("symbol %d: name without end" % (k // 8))
            name = _name(strings[strx:end])
        o.symbols.append(Symbol(name, kind, value, ovly))
    return o


def write(o, seed=False):
    """Object -> bytes.  Names are written as they are (the seed format cuts them to 8 characters)."""
    table, strings = [], bytearray()
    for s in o.symbols:
        name = s.name.encode("latin-1")
        if seed:
            table.append(struct.pack(">8sBBH", name[:8], s.type, s.ovly, s.value & 0xffff))
            continue
        strx = 0
        if name:
            strx = 4 + len(strings)
            strings += name + b"\0"
        table.append(struct.pack(">IBBH", strx, s.type, s.ovly, s.value & 0xffff))
    table = b"".join(table)
    overlays = b"".join(o.overlays or [])
    out = [struct.pack(">8H", o.magic, len(o.text), len(o.data), o.bss, len(table), o.entry, o.unused, o.flag)]
    if o.overlays is not None:
        out.append(struct.pack(">16H", o.max_ovl, *[len(v) for v in o.overlays]))
    out += [o.text, overlays, o.data]
    if not o.flag & 1:
        for part, rel in ((o.text + overlays, o.trel), (o.data, o.drel)):
            if rel is None:
                rel = [0] * (len(part) // 2)
            if len(rel) * 2 != len(part):
                raise FormatError("relocation and segment differ in length")
            out.append(pack_words(rel))
    out.append(table)
    if not seed and (o.strtab or o.strtab is None and o.symbols):
        out.append(struct.pack(">I", 4 + len(strings)) + bytes(strings))
    return b"".join(out)


# ---- archives

@dataclasses.dataclass
class Member:
    name: str
    data: bytes
    date: int = 0
    uid: int = 0
    gid: int = 0
    mode: int = 0o100644
    offset: int = 0             # of the header in the archive that was read


def is_archive(data):
    return data.startswith(ARMAG) or data.startswith(SEED_ARMAG)


def read_archive(data):
    """-> [Member] of an archive of either kind (the table of contents included)"""
    members = []
    if data.startswith(SEED_ARMAG):
        at = 2
        while at < len(data):
            if at + SEED_HDR > len(data):
                raise FormatError("member header cut off at %d" % at)
            name, date, uid, gid, mode, size = struct.unpack(">14sIBBHI", data[at:at + SEED_HDR])
            body = data[at + SEED_HDR:at + SEED_HDR + size]
            if len(body) != size:
                raise FormatError("member at %d cut off" % at)
            members.append(Member(_name(name.split(b"\0")[0]), body, date, uid, gid, mode, at))
            at += SEED_HDR + size + (size & 1)
        return members
    if not data.startswith(ARMAG):
        raise FormatError("not an archive")
    at = len(ARMAG)
    while at < len(data):
        head = data[at:at + AR_HDR]
        if len(head) != AR_HDR or head[58:] != b"`\n":
            raise FormatError("bad member header at %d" % at)
        try:
            date, uid, gid = int(head[16:28]), int(head[28:34]), int(head[34:40])
            mode, size = int(head[40:48], 8), int(head[48:58])
            long_name = int(head[3:16]) if head.startswith(b"#1/") else 0
        except ValueError:
            raise FormatError("bad number in the member header at %d" % at) from None
        total = data[at + AR_HDR:at + AR_HDR + size]
        if len(total) != size or long_name > size:
            raise FormatError("member at %d cut off" % at)
        name = total[:long_name] if long_name else head[:16].rstrip(b" ")
        members.append(Member(_name(name), total[long_name:], date, uid, gid, mode, at))
        at += AR_HDR + size + (size & 1)
    return members


def _header(name, date, uid, gid, mode, size):
    return (b"%-16.16s%-12d%-6d%-6d%-8o%-10d`\n" % (name, date, uid, gid, mode, size))


def member_bytes(m):
    """one member of a new archive, header and padding included"""
    name = m.name.encode("latin-1")
    if len(name) > 16 or b" " in name:
        total = name + m.data
        head = _header(b"#1/%d" % len(name), m.date, m.uid, m.gid, m.mode, len(total))
    else:
        total = m.data
        head = _header(name, m.date, m.uid, m.gid, m.mode, len(total))
    return head + total + (b"\n" if len(total) & 1 else b"")


def defined(data):
    """the names a member of a new archive offers to the loader, as ranlib takes them"""
    try:
        o = read(data)
    except FormatError:
        return []
    return [s.name for s in o.symbols
            if s.name and s.type & N_EXT and not (s.type & N_TYPE == N_UNDF and not s.value)]


def toc(members, date=0x7fffffff):
    """the __.SYMDEF member that ranlib would put in front of `members`.  The default date is never older than the file
    of the archive, so the loader does not call it out of date."""
    bodies = [member_bytes(m) for m in members]
    entries = [(name, k) for k, m in enumerate(members) for name in defined(m.data)]
    strings = b"".join(n.encode("latin-1") + b"\0" for n, _ in entries)
    size = 4 + 8 * len(entries) + 4 + len(strings)
    pad = size & 1
    start = len(ARMAG) + AR_HDR + size + pad
    offsets = []
    for b in bodies:
        offsets.append(start)
        start += len(b)
    table, strx = [], 0
    for name, k in entries:
        table.append(struct.pack(">II", strx, offsets[k]))
        strx += len(name.encode("latin-1")) + 1
    data = struct.pack(">I", 8 * len(entries)) + b"".join(table) + struct.pack(">I", len(strings)) + strings
    return Member(SYMDEF, data + b"\n" * pad, date, mode=0o100644)


def read_toc(data):
    """the contents of a __.SYMDEF member -> [(name, offset of the member header)]"""
    try:
        n = struct.unpack(">I", data[:4])[0]
        if n % 8:
            raise FormatError("table of contents: size is no multiple of 8")
        table = [struct.unpack(">II", data[4 + k:12 + k]) for k in range(0, n, 8)]
        size = struct.unpack(">I", data[4 + n:8 + n])[0]
    except struct.error:
        raise FormatError("table of contents cut off") from None
    strings = data[8 + n:8 + n + size]
    if len(strings) != size:
        raise FormatError("table of contents: strings cut off")
    out = []
    for strx, off in table:
        end = strings.find(b"\0", strx)
        if strx >= size or end < 0:
            raise FormatError("table of contents: string offset %d outside the strings" % strx)
        out.append((_name(strings[strx:end]), off))
    return out


def write_archive(members, seed=False, ranlib=False):
    """[Member] -> bytes.  ranlib=True puts a new table of contents in front (and drops an old one)."""
    if seed:
        out = [SEED_ARMAG]
        for m in members:
            out.append(struct.pack(">14sIBBHI", m.name.encode("latin-1")[:14], m.date, m.uid, m.gid, m.mode, len(m.data))
                       + m.data + bytes(len(m.data) & 1))
        return b"".join(out)
    if ranlib:
        members = [m for m in members if m.name != SYMDEF]
        members = [toc(members)] + members
    return ARMAG + b"".join(member_bytes(m) for m in members)


# ---- checker

def check_object(data, seed=False):
    """-> [problem] of one object or program"""
    try:
        o = read(data, seed)
    except FormatError as e:
        return [str(e)]
    bad = []
    if o.flag & ~1:
        bad.append("unknown bits in a_flag")
    for what, n in (("text", len(o.text)), ("data", len(o.data))):
        if n & 1:
            bad.append("size of the %s is odd" % what)
    if o.overlays is not None:
        biggest = max(len(v) for v in o.overlays)
        if o.max_ovl != biggest:
            bad.append("max_ovl is %d, the largest overlay %d" % (o.max_ovl, biggest))
    for k, s in enumerate(o.symbols):
        if len(s.name) > NAMESIZE:
            bad.append("symbol %d: name longer than %d characters" % (k, NAMESIZE))
        if s.type & ~(N_EXT | N_TYPE) or s.type & N_TYPE not in (N_UNDF, N_ABS, N_TEXT, N_DATA, N_BSS, N_REG, N_SN, N_FN):
            bad.append("symbol %d: unknown type %02x" % (k, s.type))
    for what, rel in (("text", o.trel), ("data", o.drel)):
        for k, r in enumerate(rel or []):
            where = "%s word %d" % (what, k)
            segment = r & R_SEG
            if segment > R_EXT:
                bad.append("%s: unknown segment in relocation word %04x" % (where, r))
            elif segment != R_EXT:
                if r >> 4:
                    bad.append("%s: symbol number in a relocation word that is not external" % where)
            elif r >> 4 >= len(o.symbols):
                bad.append("%s: relocation names symbol %d of %d" % (where, r >> 4, len(o.symbols)))
            else:
                s = o.symbols[r >> 4]
                if not s.type & N_EXT or s.type & N_TYPE not in (N_UNDF, N_TEXT):
                    bad.append("%s: relocation names a symbol that is not external" % where)
    return bad


def check_data(data, seed=False):
    """-> [problem] of an object, program or archive; "" for a sound one"""
    if not is_archive(data):
        return check_object(data, seed)
    old = data.startswith(SEED_ARMAG)
    try:
        members = read_archive(data)
    except FormatError as e:
        return [str(e)]
    bad = []
    by_offset = {m.offset: m for m in members}
    for k, m in enumerate(members):
        if m.name == SYMDEF and not old:
            if k:
                bad.append("the table of contents is not the first member")
            try:
                entries = read_toc(m.data)
            except FormatError as e:
                bad.append(str(e))
                continue
            for name, off in entries:
                if off not in by_offset:
                    bad.append("table of contents: %s at %d, where no member starts" % (name, off))
                elif name not in [n[:NAMESIZE] for n in defined(by_offset[off].data)]:
                    bad.append("table of contents: %s is not defined by %s" % (name, by_offset[off].name))
            continue
        if m.data[:1] == b"\xe8":
            bad += ["%s: %s" % (m.name, p) for p in check_object(m.data, old)]
    return bad


def check(path, seed=False):
    """-> [problem] of the file at `path`"""
    with open(path, "rb") as f:
        return check_data(f.read(), seed)


# ---- listing

TYPES = {N_UNDF: "u", N_ABS: "a", N_TEXT: "t", N_DATA: "d", N_BSS: "b", N_REG: "r", N_SN: "s", N_FN: "f"}


def listing(o):
    lines = ["magic %04x  text %d  data %d  bss %d  syms %d  entry %04x  flag %d"
             % (o.magic, len(o.text), len(o.data), o.bss, len(o.symbols), o.entry, o.flag)]
    if o.overlays is not None:
        lines.append("overlays " + " ".join(str(len(v)) for v in o.overlays))
    for k, s in enumerate(o.symbols):
        c = TYPES.get(s.type & N_TYPE, "?")
        if s.type & N_TYPE == N_UNDF and s.value:
            c = "c"
        lines.append("%4d %04x %s %s%s" % (k, s.value, c.upper() if s.type & N_EXT else c, s.name,
                                           " ovly %d" % s.ovly if s.ovly else ""))
    for what, rel in (("text", o.trel), ("data", o.drel)):
        for k, r in enumerate(rel or []):
            if r:
                segment = {0: "abs", 2: "text", 4: "data", 6: "bss", 8: "ext"}.get(r & R_SEG, "?")
                lines.append("reloc %s %04x %s%s%s" % (what, 2 * k, segment,
                                                       " %d" % (r >> 4) if r & R_SEG == R_EXT else "",
                                                       " pcrel" if r & R_PCREL else ""))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="aout.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", action="store_true", help="objects have the 12-byte symbols of the MUTOS tools")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    status = 0
    for path in a.files:
        try:
            with open(path, "rb") as f:
                data = f.read()
            seed = a.seed or data.startswith(SEED_ARMAG)
            if a.check:
                for p in check_data(data, seed):
                    print("%s: %s" % (path, p))
                    status = 1
            elif is_archive(data):
                for m in read_archive(data):
                    print("%s(%s): %d bytes" % (path, m.name, len(m.data)))
                    if m.name != SYMDEF and m.data[:1] == b"\xe8":
                        sys.stdout.write(listing(read(m.data, seed)))
                    elif m.name == SYMDEF:
                        for name, off in read_toc(m.data):
                            print("%8d %s" % (off, name))
            else:
                print(path + ":")
                sys.stdout.write(listing(read(data, seed)))
        except (OSError, FormatError) as e:
            print("%s: %s" % (path, e), file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
