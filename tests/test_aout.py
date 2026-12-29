"""tools/aout.py: reader, writer and checker of objects and archives (plan M1.1)."""
import random
import struct

import pytest

import aout
from objutil import B, D, T, U, X, archive, define, obj, ref, sym


def random_object(rnd, seed=False):
    text = [rnd.randrange(65536) for _ in range(rnd.randrange(20))]
    data = [rnd.randrange(65536) for _ in range(rnd.randrange(10))]
    symbols = []
    for k in range(rnd.randrange(12)):
        length = rnd.randrange(0 if not seed else 1, 9 if seed else 33)
        name = "".join(rnd.choice("_abcXYZ019~$") for _ in range(length))
        kind = rnd.choice([U, T, D, B, aout.N_ABS]) | rnd.choice([0, X])
        symbols.append(aout.Symbol(name, kind, rnd.randrange(65536), 0 if seed else rnd.randrange(16)))
    flag = rnd.randrange(2)
    o = aout.Object(magic=rnd.choice(aout.MAGICS[:4]), text=aout.pack_words(text), data=aout.pack_words(data),
                    bss=rnd.randrange(65536), entry=rnd.randrange(65536), flag=flag, symbols=symbols)
    if not flag:
        o.trel = [rnd.randrange(65536) for _ in text]
        o.drel = [rnd.randrange(65536) for _ in data]
    if seed:
        o.strtab = None
    return o


@pytest.mark.parametrize("seed", [False, True], ids=["new", "seed"])
def test_round_trip_of_random_objects(seed):
    rnd = random.Random(1987)
    for _ in range(300):
        o = random_object(rnd, seed)
        data = aout.write(o, seed)
        back = aout.read(data, seed)
        assert aout.write(back, seed) == data
        for name in ("magic", "text", "data", "bss", "entry", "flag", "trel", "drel", "symbols"):
            assert getattr(back, name) == getattr(o, name), name


def test_round_trip_of_overlays():
    ov = [aout.pack_words([k] * k) for k in range(aout.NOVL)]
    o = aout.Object(magic=aout.A_MAGIC6, text=b"\1\2", data=b"\3\4", overlays=ov, max_ovl=28, flag=1,
                    symbols=[aout.Symbol("_f", X | T, 4, 3)])
    data = aout.write(o)
    back = aout.read(data)
    assert back.overlays == ov and back.max_ovl == 28 and back.symbols == o.symbols and aout.write(back) == data
    assert aout.check_data(data) == []


def test_layout_of_a_new_object():
    """the bytes of the header, a symbol and the string table, written out"""
    data = obj(text=[0x1234], symbols=[sym("_main", X | T, 2)])
    assert data[:16] == bytes.fromhex("e807 0002 0000 0000 0008 0000 0000 0000".replace(" ", ""))
    assert data[16:20] == bytes.fromhex("12340000")
    assert data[20:28] == struct.pack(">IBBH", 4, 0x22, 0, 2)
    assert data[28:] == struct.pack(">I", 10) + b"_main\0"


def test_names_of_32_and_33_characters():
    a, b = "_" + "a" * 31, "_" + "a" * 31 + "b"
    assert aout.check_data(obj(symbols=[sym(a, X | U)])) == []
    assert any("longer than 32" in p for p in aout.check_data(obj(symbols=[sym(b, X | U)])))
    o = aout.read(obj(symbols=[sym(a, X | U), sym(b, X | U)]))
    assert [s.name for s in o.symbols] == [a, b]


def damaged(data, at, value):
    return data[:at] + value + data[at + len(value):]


def good():
    """one text word with an external relocation, one data word, one symbol: header 16, text 2, data 2, relocation 4,
    symbol at 24, string table at 32"""
    return obj(text=[0], data=[0], symbols=[sym("_x", X | U)], trel=[aout.reloc(aout.R_EXT, 0)])


DEFECTS = {
    "magic": (lambda g: damaged(g, 0, b"\x01\x07"), "bad magic"),
    "short header": (lambda g: g[:10], "shorter than a header"),
    "cut in the text": (lambda g: g[:17], "ends in the text"),
    "cut in the data": (lambda g: g[:19], "ends in the data"),
    "cut in the relocation": (lambda g: g[:21], "ends in the relocation"),
    "cut in the symbols": (lambda g: g[:28], "ends in the symbols"),
    "symbol size": (lambda g: damaged(g, 8, b"\0\7"), "no multiple of 8"),
    "no string table": (lambda g: g[:32], "no string table"),
    "string table length": (lambda g: damaged(g, 32, struct.pack(">I", 99)), "length of the string table"),
    "trailing bytes": (lambda g: g + b"\0", "length of the string table"),
    "string offset high": (lambda g: damaged(g, 24, struct.pack(">I", 7)), "outside the table"),
    "string offset in the length": (lambda g: damaged(g, 24, struct.pack(">I", 2)), "outside the table"),
    "name without end": (lambda g: damaged(g, len(g) - 1, b"x"), "without end"),
    "a_flag": (lambda g: damaged(g, 14, b"\0\2"), "a_flag"),
    "type": (lambda g: damaged(g, 28, b"\x2b"), "unknown type"),
    "relocation segment": (lambda g: damaged(g, 20, b"\0\x0a"), "unknown segment"),
    "relocation symbol": (lambda g: damaged(g, 20, b"\0\x18"), "symbol 1 of 1"),
    "number without external": (lambda g: damaged(g, 20, b"\0\x12"), "not external"),
    "external to a local": (lambda g: damaged(g, 28, b"\x02"), "not external"),
}


@pytest.mark.parametrize("what", DEFECTS)
def test_every_defect_is_noticed(what):
    change, message = DEFECTS[what]
    assert aout.check_data(good()) == []
    problems = aout.check_data(change(good()))
    assert any(message in p for p in problems), problems


def test_odd_sizes_and_overlay_maximum():
    o = aout.Object(text=b"\1", flag=1)
    assert any("odd" in p for p in aout.check_data(aout.write(o)))
    o = aout.Object(magic=aout.A_MAGIC5, overlays=[b"\0\0"] + [b""] * 14, max_ovl=4, flag=1)
    assert any("max_ovl" in p for p in aout.check_data(aout.write(o)))


def test_archives_of_both_kinds():
    members = [aout.Member("a.o", define("_a"), 5, 1, 2), aout.Member("a_long_member_name.o", b"xyz", 6),
               aout.Member("with blank", b"1", 7)]
    new = aout.write_archive(members)
    assert new.startswith(b"!<arch>\n")
    back = aout.read_archive(new)
    assert [(m.name, m.data, m.date, m.uid, m.gid) for m in back] == [(m.name, m.data, m.date, m.uid, m.gid) for m in members]
    assert b"#1/20" in new and b"#1/10" in new and aout.check_data(new) == []
    old = aout.write_archive(members[:1], seed=True)
    assert old[:2] == b"\xff\x65" and aout.read_archive(old)[0].data == members[0].data


def test_table_of_contents():
    common = obj(symbols=[sym("_c", X | U, 6)])
    data = archive([("odd_long_name_1.o", define("_f")), ("u.o", ref("_f")), ("c.o", common)])
    members = aout.read_archive(data)
    assert members[0].name == "__.SYMDEF"
    assert aout.read_toc(members[0].data) == [("_f", members[1].offset), ("_c", members[3].offset)]
    assert aout.check_data(data) == []
    at = data.index(b"_f\0_c\0")
    assert any("not defined by" in p for p in aout.check_data(damaged(data, at, b"_g")))
    broken = damaged(data, 8 + 60 + 4 + 4, struct.pack(">I", members[1].offset + 1))
    assert any("no member starts" in p for p in aout.check_data(broken))


@pytest.mark.parametrize("damage, message", [(lambda d: d[:-3], "cut off"), (lambda d: damaged(d, 8 + 58, b"xx"), "header"),
                                             (lambda d: damaged(d, 8 + 48, b"1x"), "bad number")])
def test_damaged_archives(damage, message):
    data = aout.write_archive([aout.Member("a.o", define("_a"))])
    assert any(message in p for p in aout.check_data(damage(data))), aout.check_data(damage(data))


def test_listing_from_the_command_line(tmp_path, capsys):
    path = tmp_path / "x.o"
    path.write_bytes(good())
    assert aout.main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "0000 U _x" in out and "reloc text 0000 ext 0" in out
    assert aout.main(["--check", str(path)]) == 0
    path.write_bytes(good()[:30])
    assert aout.main(["--check", str(path)]) == 1
