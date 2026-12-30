"""The limits of the as of BSD 8000 (usr/src/bin/as/z8001/as.h): the largest input that fits, and one above."""
import os
import re

import pytest

import aout
import tc
from asutil import assemble, names, ok

pytestmark = pytest.mark.system

HEADER = os.path.join(tc.SRC, "bin", "as", "z8001", "as.h")


def limit(name):
    with open(HEADER) as f:
        return int(re.search(r"(?m)^#define\t%s\t+(\d+)" % name, f.read()).group(1))


def record(name):
    """bytes a symbol takes: ten of header, the name and its zero byte, even"""
    return (10 + len(name) + 1 + 1) & ~1


def externals(symbols):
    """a module that declares the symbols, without any other name"""
    """a module of the full keywords, so that there are no names but its own and these"""
    return "c_ module\nexternal\n%send c_\n" % "".join("%s word\n" % n for n in symbols)


def calls(symbols):
    """the same with a procedure _main that calls them"""
    body = "internal\n_main procedure\nentry\n%send _main\n" % "".join("call %s\n" % s for s in symbols)
    return externals(symbols).replace("end c_", body + "end c_")


def filling(space):
    """names whose records, with that of the module name, are exactly `space` bytes"""
    left = space - record("c_")
    long_ = next(k for k in range(64) if (left - k * record("_" + "x" * 30)) % 16 == 0)
    short = (left - long_ * record("_" + "x" * 30)) // 16
    out = ["_%030d" % k for k in range(long_)] + ["_%04d" % k for k in range(short)]
    assert record("c_") + sum(map(record, out)) == space
    return out


@pytest.fixture
def run(newas, tmp_path):
    count = [0]

    def go(text, *args, **kw):
        count[0] += 1
        kw.setdefault("timeout", 600)
        return assemble(newas, tmp_path / str(count[0]), text, *args, **kw)

    return go


def test_symbol_space(run):
    space = 2 * limit("SYMWORDS")
    symbols = filling(space)
    assert len(symbols) < limit("NHASH") and len(symbols) > 1500
    assert len(ok(run(externals(symbols))).symbols) == len(symbols)     # a declaration is a use
    bigger = symbols[:-1] + [symbols[-1] + "xx"]                # two bytes more
    r = run(externals(bigger))
    assert r.status == 2 and r.output == "as: symbol table overflow\n", r.output
    assert not r.executable("a.o")


def test_as_many_symbols_as_fit_are_written_and_linked(run):
    """the symbols are used, so they reach the output and the string table"""
    space = 2 * limit("SYMWORDS")
    symbols = filling(space - record("_main"))
    o = ok(run(calls(symbols), timeout=900))
    assert [n for n in names(o) if n != "_main"] == symbols and len([w for w in o.trel if w]) == len(symbols)


def test_the_largest_files_fit(c1tools, newas, tmp_path):
    """the largest source of the compiler and the tools, not stripped of its debug lines"""
    r = tc.compile(os.path.join(tc.SRC, "lib", "cpp", "cpp.c"), str(tmp_path), c1tools, stop="s",
                   defines=tc.CPP_DEFINES, includes=[tc.CPPDIR] + tc.cpp_includes(c1tools))
    with open(r.path, "rb") as f:
        text = f.read().decode("latin-1")
    assert len(text) > 70000
    o = ok(assemble(newas, tmp_path / "a", text, timeout=600))
    used = sum(map(record, names(o)))
    print("symbols", len(o.symbols), "bytes", used)
    assert used < 2 * limit("SYMWORDS") * 9 // 10


def procedures(n):
    body = "".join("G\t_f%d\tPR\n~~f%d:\nE\nend _f%d\n" % (k, k, k) for k in range(n))
    return "c_ module\nconstant\nG := global\nPR := procedure\nE := entry\nI := internal\nI\n%send c_\n" % body


def test_procedures_of_a_module(run):
    n = limit("NAREA")
    assert len(ok(run(procedures(n))).symbols) >= n
    r = run(procedures(n + 1))
    assert r.status == 2 and r.output == "as: too many procedures\n", r.output


def test_constant_text(run):
    size = limit("CPSIZE")

    def text(total):
        sizes = [88] * (total // 88)
        sizes[-1] += total - sum(sizes)
        return "c_ module\nconstant\n%send c_\n" % "".join("c%d := %s\n" % (k, "1" * (s - 1)) for k, s in enumerate(sizes))

    ok(run(text(size)))
    r = run(text(size + 1))
    assert r.status == 2 and r.output == "as: constant text overflow\n", r.output


def test_source_files(run):
    n = limit("NFILE")
    files = {"a.s": "c_ module\n", "z.s": "end c_\n"}
    files.update({"%02d.s" % k: "\n" for k in range(n - 1)})
    order = ["a.s"] + sorted(k for k in files if k[0].isdigit())
    ok(run(files, "-u", "-o", "a.o", *(order[:n - 1] + ["z.s"])))
    r = run(files, "-u", "-o", "a.o", *(order[:n] + ["z.s"]))
    assert r.status == 2 and r.output == "as: too many files\n", r.output


def smaller(c1tools, out, edits):
    return tc.build_as(c1tools, str(out), edits={"as.h": edits})


def test_symbols_for_relocation(c1tools, tmp_path):
    """the field of a relocation word holds %d symbols; the check is tried with a smaller number""" % 4096
    assert limit("MAXREL") == aout.MAXSYMS
    program = smaller(c1tools, tmp_path / "build", [("#define\tMAXREL\t\t4096", "#define\tMAXREL\t\t8")])

    def text(n):
        return calls(["_s%d" % k for k in range(n)])

    ok(assemble(program, tmp_path / "1", text(8)))
    r = assemble(program, tmp_path / "2", text(9))
    assert r.status == 2 and r.output == "as: too many symbols for relocation\n", r.output


def test_the_hash_table(c1tools, tmp_path):
    """names short enough for the space are fewer than the slots; the check is tried with fewer slots"""
    assert 2 * limit("SYMWORDS") // record("_") < limit("NHASH") + 100
    program = smaller(c1tools, tmp_path / "build", [("#define\tNHASH\t\t2503", "#define\tNHASH\t\t11")])
    ten = ["_%d" % k for k in range(9)]                     # and the module name
    ok(assemble(program, tmp_path / "1", externals(ten)))
    r = assemble(program, tmp_path / "2", externals(ten + ["_x"]))
    assert r.status == 2 and r.output == "as: symbol table overflow\n", r.output
