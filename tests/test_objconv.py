"""tools/objconv.py: seed objects and archives in the new format (plan M1.1)."""
import pytest

import aout
import objconv
from objutil import B, D, T, U, X


def seed_object(symbols, text=(0,), data=(), bss=0, trel=None, flag=0):
    o = aout.Object(text=aout.pack_words(text), data=aout.pack_words(data), bss=bss, flag=flag, symbols=symbols)
    if not flag:
        o.trel = list(trel or [0] * len(text))
        o.drel = [0] * len(data)
    return aout.write(o, seed=True)


def test_everything_but_the_symbols_stays():
    data = seed_object([aout.Symbol("_getgrgi", X | U), aout.Symbol("~f", T, 2, 0), aout.Symbol("_b", X | B, 6, 0)],
                       text=(1, 2), data=(3,), bss=8, trel=[aout.reloc(aout.R_EXT, 0), 6])
    a, b = aout.read(data, seed=True), aout.read(objconv.convert(data))
    for name in ("magic", "text", "data", "bss", "entry", "flag", "trel", "drel", "symbols"):
        assert getattr(a, name) == getattr(b, name), name
    assert aout.check_data(objconv.convert(data)) == []


def test_table_of_full_names(tmp_path):
    data = seed_object([aout.Symbol("_getgrgi", X | U), aout.Symbol("_getgrgi", T, 4), aout.Symbol("_getgrna", X | U)])
    out = aout.read(objconv.convert(data, {"_getgrgi": "_getgrgid"}))
    assert [s.name for s in out.symbols] == ["_getgrgid", "_getgrgi", "_getgrna"]    # local names stay
    for bad in ({"_getgr": "_getgrgid"}, {"_getgrgi": "_other_one"}, {"_getgrgi": "_getgrgi"}):
        with pytest.raises(aout.FormatError):
            objconv.convert(data, bad)


def test_command_line(tmp_path, capsys):
    (tmp_path / "in.o").write_bytes(seed_object([aout.Symbol("_getgrgi", X | U), aout.Symbol("_getgrna", X | U)]))
    (tmp_path / "names").write_text("# comment\n_getgrgi _getgrgid\n")
    args = ["-m", str(tmp_path / "names"), "-n", "_getgrna=_getgrnam", str(tmp_path / "in.o"), str(tmp_path / "out.o")]
    assert objconv.main(args) == 0
    assert [s.name for s in aout.read((tmp_path / "out.o").read_bytes()).symbols] == ["_getgrgid", "_getgrnam"]
    (tmp_path / "names").write_text("one two three\n")
    assert objconv.main(args) == 1 and "not two names" in capsys.readouterr().err


def test_archive_gets_a_table_of_contents():
    members = [aout.Member("a.o", seed_object([aout.Symbol("_a", X | T)]), 9),
               aout.Member("b.o", seed_object([aout.Symbol("_b", X | D)]), 9)]
    out = objconv.convert(aout.write_archive(members, seed=True))
    got = aout.read_archive(out)
    assert [m.name for m in got] == ["__.SYMDEF", "a.o", "b.o"]
    assert [n for n, _ in aout.read_toc(got[0].data)] == ["_a", "_b"]
    assert aout.check_data(out) == []
    with pytest.raises(aout.FormatError):
        objconv.convert(out)


@pytest.mark.system
def test_seed_library_and_start_file(seed):
    with open(seed.libc, "rb") as f:
        old = f.read()
    with open(seed.crt0, "rb") as f:
        crt0 = f.read()
    new = objconv.convert(old)
    assert aout.check_data(new) == [] and aout.check_data(objconv.convert(crt0)) == []
    a, b = aout.read_archive(old), aout.read_archive(new)[1:]
    assert [(m.name, len(aout.read(m.data, True).text), aout.read(m.data, True).symbols) for m in a] == \
        [(m.name, len(aout.read(m.data).text), aout.read(m.data).symbols) for m in b]
