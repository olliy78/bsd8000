"""The tables of tools/fs211.py are the layout our compiler gives the headers of PL500: tests/data/fs211/offsets.c,
built with cpp, c0, c1, as and ld for the libc of 2.11BSD and run under m8krun."""
import os

import pytest

import env
import fs211
import libcutil
import tc

SOURCE = os.path.join(env.ROOT, "tests", "data", "fs211", "offsets.c")
pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def printed(seed, tmp_path_factory):
    lib = libcutil.Libc(tmp_path_factory.mktemp("offsets"))
    run = tmp_path_factory.mktemp("offsets-run")
    return libcutil.output(lib.program("offsets", [SOURCE]), run).splitlines()


def expected():
    """the lines that offsets.c prints, from the tables of fs211"""
    sizes = {"fs": fs211.FS_SIZE, "fblk": fs211.FBLK_SIZE, "dinode": fs211.DINODE_SIZE,
             "direct": fs211.DIRHDR_SIZE + fs211.MAXNAMLEN + 1, "icommon1": 12, "icommon2": 12, "dirtemplate": 20}
    out = ["sizeof %s %d" % kv for kv in sizes.items()]
    width = {"b": 1, "h": 2, "H": 2, "L": 4}

    def size(fmt):
        return int(fmt[1:]) if fmt[0] == "s" else width[fmt[0]] * len(fmt)

    out += ["fs.fs_%s %d %d" % (n, o, size(f)) for n, (o, f) in fs211.FS_FIELDS.items()]
    out += ["fblk.df_nfree 0 2", "fblk.df_free 2 %d" % (4 * fs211.NICFREE)]
    names = {"addr": "di_addr", "reserved": "di_reserved", "flags": "di_flags"}
    out += ["dinode.%s %d %d" % (names.get(n, "ic_" + n), o, size(f))
            for n, (o, f) in sorted(fs211.DINODE_FIELDS.items(), key=lambda kv: kv[1][0])]
    out += ["direct.d_ino 0 2", "direct.d_reclen 2 2", "direct.d_namlen 4 2",
            "direct.d_name %d %d" % (fs211.DIRHDR_SIZE, fs211.MAXNAMLEN + 1)]
    names = ["DEV_BSIZE", "SUPERB", "ROOTINO", "LOSTFOUNDINO", "NICINOD", "NICFREE", "MAXMNTLEN", "INOPB", "NINDIR",
             "NDADDR", "NIADDR", "NADDR", "DIRBLKSIZ", "MAXNAMLEN", "MAXSYMLINKS", "MAXPATHLEN", "MNT_CLEAN",
             "MNT_WASCLEAN", "IFMT", "IFCHR", "IFDIR", "IFBLK", "IFREG", "IFLNK", "IFSOCK"]
    out += ["const %s %d" % (n, getattr(fs211, "BSIZE" if n == "DEV_BSIZE" else n)) for n in names]
    out += ["const %s %d" % kv for kv in (("UF_NODUMP", 1), ("UF_IMMUTABLE", 2), ("UF_APPEND", 4),
                                          ("SF_ARCHIVED", 0x100), ("SF_IMMUTABLE", 0x200), ("SF_APPEND", 0x400))]
    # itod, itoo: where the tool looks for an inode
    fs = fs211.FileSystem.__new__(fs211.FileSystem)
    fs.sb = fs211.SuperBlock()
    fs.sb.isize = 100
    out += ["const itod(1) %d" % fs._ipos(1)[0], "const itoo(1) %d" % (fs._ipos(1)[1] // 64),
            "const itod(16) %d" % fs._ipos(16)[0], "const itod(17) %d" % fs._ipos(17)[0],
            "const itoo(17) %d" % (fs._ipos(17)[1] // 64)]
    # the byte order: a long as four bytes
    buf = bytearray(4)
    fs211.Codec().put32(buf, 0, 0x01020304)
    out.append("order %d %d %d %d" % tuple(buf))
    return out


def test_layout(printed):
    assert printed == expected()


@pytest.mark.parametrize("table,field,wrong", [
    ("FS_FIELDS", "tfree", (416, "L")),        # as if a long were aligned to 4 bytes
    ("DINODE_FIELDS", "flags", (40, "H")),
])
def test_counter_wrong_table(printed, monkeypatch, table, field, wrong):
    monkeypatch.setitem(getattr(fs211, table), field, wrong)
    want = expected()
    differ = [(a, b) for a, b in zip(printed, want) if a != b]
    assert len(differ) == 1 and field in differ[0][0], differ
