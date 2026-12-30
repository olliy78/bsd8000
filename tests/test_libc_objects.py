"""The libc of 2.11BSD for the Z8001 as a whole (plan M1.6): every member compiles, everything the PL500 libc defines is
defined (or listed with its reason in tests/data/libc/absent.txt), no member refers to a symbol nobody defines, and a
program gets the floating point and overlay parts only when it uses them."""
import os
import re
import struct

import pytest

import aout
import libcutil
import tc

pytestmark = pytest.mark.system
LIBC = tc.LIBC
PARTS = ("gen", "inet", "net", "ns", "stdio", "stdlib", "string", "compat-4.1", "compat-sys5", "compat-43",
         "net/named", "pdp/crt", "pdp/csu", "pdp/gen", "pdp/net", "pdp/sys")


def absent():
    """{symbol or object name: reason}"""
    out = {}
    for line in libcutil.text("absent.txt").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            name, reason = line.split(None, 1)
            out[name] = reason
    return out


def assembler_symbols(path):
    """the global names a PDP-11 source defines"""
    with open(path, encoding="latin-1") as f:
        text = re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)
    text = re.sub(r"//.*", "", text)
    text = re.sub(r"(?m)(?<!')/ .*$", "", text)
    out = {"_" + n for n in re.findall(r"(?m)^\s*ENTRY\((\w+)\)", text)}
    out |= set(re.findall(r"(?m)^\s*ASENTRY\((\w+)\)", text))
    globl = {n for line in re.findall(r"(?m)^\s*\.globl\s+([\w, \t]+)", text) for n in re.findall(r"\w+", line)}
    globl |= set(re.findall(r"(?m)^\s*\.comm\s+(\w+)", text))
    defined = set(re.findall(r"(?m)^\s*(\w+):", text)) | set(re.findall(r"(?m)^\s*(\w+)\s*=[^=]", text))
    defined |= set(re.findall(r"(?m)^\s*\.comm\s+(\w+)", text))
    return out | (globl & defined)


def wanted():
    """-> ({object name of a PL500 Makefile}, {symbol of the PDP-11 assembler and system call lists})"""
    objects, symbols = set(), set()
    for part in PARTS:
        makefile = os.path.join(LIBC, part, "Makefile")
        for variable in ("OBJS", "PDPOBJS", "NORM1", "NORM2", "LONG", "ERROR", "NOERROR"):
            names = tc.makefile_objects(makefile, variable)
            if part == "pdp/sys" and variable not in ("OBJS", "PDPOBJS"):
                symbols |= {"_" + n for n in names}
                continue
            objects |= set(names)
        if part.startswith("pdp/"):
            for n in tc.makefile_objects(makefile):
                source = os.path.join(LIBC, part, n + ".s")
                if os.path.isfile(source):
                    symbols |= assembler_symbols(source)
    return objects, symbols


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


def members(lib):
    with open(lib.tools.libc, "rb") as f:
        data = f.read()
    return [m for m in aout.read_archive(data) if m.name != aout.SYMDEF]


def symbols_of(data):
    """-> (defined, undefined) names of an object"""
    o = aout.read(data)
    defined = set(aout.defined(data))
    undefined = {s.name for s in o.symbols if s.type == aout.N_EXT | aout.N_UNDF and not s.value}
    return defined, undefined


def all_symbols(lib, extra=False):
    """of crt0 and libc.a; `extra`: and of mcrt0.o"""
    defined, undefined = set(), set()
    with open(lib.tools.crt0, "rb") as f:
        objects = [f.read()] + [m.data for m in members(lib)]
    if extra:
        with open(os.path.join(os.path.dirname(lib.tools.libc), "mcrt0.o"), "rb") as f:
            objects.append(f.read())
    for data in objects:
        d, u = symbols_of(data)
        defined |= d
        undefined |= u
    return defined, undefined


def test_everything_compiled(lib):
    names = [m.name for m in members(lib)]
    sources = [n + ".o" for n, _, _, _ in tc.libc_sources()]
    assert sorted(names) == sorted(sources) and len(names) > 340, len(names)


def test_every_symbol_of_pl500(lib):
    objects, symbols = wanted()
    assert len(objects) > 250 and len(symbols) > 120, (len(objects), len(symbols))
    reasons = absent()
    defined, _ = all_symbols(lib, extra=True)
    names = {m.name[:-2] for m in members(lib)} | {"crt0", "mcrt0", "mon"}
    missing = sorted(n for n in objects - names if n + ".o" not in reasons)
    missing += sorted(s for s in symbols - defined if s not in reasons)
    assert not missing, missing
    stale = sorted(k for k in reasons if (k[:-2] in names if k.endswith(".o") else k in defined))
    assert not stale, "listed as absent but there: %s" % stale


def test_nothing_refers_into_the_void(lib):
    defined, undefined = all_symbols(lib)
    assert sorted(undefined - defined - {"_main", "_end", "_etext", "_edata", "end", "etext", "edata"}) == []


def test_archive_order(lib):
    """the order PL500's Makefile makes: a user of findfp before it, then exit and fakcu; pfcom, vfprintf, fpfcom"""
    names = [m.name for m in members(lib)]
    at = names.index
    assert at("printf.o") < at("findfp.o") and at("findfp.o") + 1 == at("exit.o") and at("exit.o") + 1 == at("fakcu.o")
    assert at("pfcom.o") < at("vfscanf.o") < at("fsfloat.o") < at("vfprintf.o") < at("fpfcom.o")
    with open(lib.tools.libc, "rb") as f:
        head = aout.read_archive(f.read())[0]
    assert head.name == aout.SYMDEF


def linked(lib, name, source):
    """-> the names of the symbols of the program"""
    path = lib.program(name, {name + ".c": source})
    with open(path, "rb") as f:
        return {s.name for s in aout.read(f.read()).symbols}


FLOATING = {"~__pfcom", "_ecvt", "_fcvt", "_atof", "_modf", "_ldexp"}


def test_floating_point_only_when_used(lib):
    plain = linked(lib, "plain", '#include <stdio.h>\nint x;\nint main() { char s[9]; printf("%d %s\\n", 1, "a"); '
                                 'sscanf("7", "%d", &x); scanf("%s", s); fprintf(stderr, "x"); return (0); }\n')
    assert "fltused" not in plain and not plain & {"_ecvt", "_atof", "_modf"}, plain & FLOATING
    real = linked(lib, "real", '#include <stdio.h>\ndouble d;\nint main() { d = 2.5; printf("%g\\n", d); return (0); }\n')
    assert "fltused" in real and "_ecvt" in real
    scan = linked(lib, "scan", '#include <stdio.h>\ndouble d;\nint main() { sscanf("2.5", "%lf", &d); '
                               'return (d > 2.0 ? 0 : 1); }\n')
    assert "fltused" in scan and "_atof" in scan


def test_overlay_code_only_with_overlays(lib):
    names = linked(lib, "jumps", '#include <stdio.h>\n#include <setjmp.h>\njmp_buf e;\nint main() { if (!setjmp(e)) '
                                 'longjmp(e, 1); if (vfork() == 0) _exit(0); return (0); }\n')
    assert not [n for n in names if n.startswith("ovhndlr") or n == "ovtab"], names
    assert "ovtop" in names


def test_stdio_only_when_used(lib):
    names = linked(lib, "quiet", "int main() { write(1, \"x\", 1); return (0); }\n")
    assert "~__sfp" not in names and "~printf" not in names and "~__swrite" not in names


# ---- counter-checks

def test_counter_missing_member(tmp_path):
    bad = libcutil.Libc(tmp_path / "libc", leave_out=("strlen.o", "ffs.o"))
    with pytest.raises(AssertionError, match="_strlen|strlen"):
        test_every_symbol_of_pl500(bad)
    with pytest.raises(AssertionError, match="_strlen"):
        test_nothing_refers_into_the_void(bad)


def test_counter_archive_order(tmp_path, monkeypatch):
    """without the move of vfprintf behind pfcom the empty conversion of scanf wins over the real one"""
    monkeypatch.setattr(tc, "LIBC_MOVES", (("findfp.o", "exit.o"), ("exit.o", "fakcu.o"), ("vfprintf.o", "fpfcom.o")))
    bad = libcutil.Libc(tmp_path / "libc")
    with pytest.raises(AssertionError):
        test_floating_point_only_when_used(bad)


def test_counter_ovfix_pulls_in_overlays(tmp_path):
    bad = libcutil.Libc(tmp_path / "libc", edits={"z8001/gen/ovfix.s": [
        ("l_from:\n\tld\tr5,r2\n", "l_from:\n\tld\tr5,#ovtab\n\tld\tr5,r2\n"),
        ("X\tovbase\tW\n", "X\tovbase\tW\nX\tovtab\tW\n")]})
    with pytest.raises((AssertionError, tc.ToolError)):
        test_overlay_code_only_with_overlays(bad)


def test_profiling(lib, tmp_path):
    """"cc -p": mcrt0 instead of crt0, calls of mcount counted, mon.out written in exit()"""
    source = """
int f(n) { return (n + 1); }
int main() { int i, x; x = 0; for (i = 0; i < 1000; i++) x = f(x); for (i = 0; i < 40; i++) x += g(); return (x != 1040); }
int g() { return (1); }
"""
    d = tmp_path / "w"
    d.mkdir()
    c = d / "prof.c"
    c.write_text(source, encoding="ascii")
    obj = tc.compile(str(c), str(d / "obj"), lib.tools, c0_options=["-P"]).path
    path = tc.link([obj], str(d / "prof"), lib.tools.replace(crt0=os.path.join(os.path.dirname(lib.tools.libc), "mcrt0.o"))).path
    run = tmp_path / "run"
    run.mkdir()
    status, out = libcutil.run(path, run)
    assert status == 0, (status, out)
    data = (run / "mon.out").read_bytes()
    low, high, count = struct.unpack(">3H", data[:6])
    calls = sorted(n for pc, n in (struct.unpack(">HL", data[6 + 6 * k:12 + 6 * k]) for k in range(count)) if n)
    assert 0 < low < high and calls == [1, 40, 1000], (low, high, count, calls)


BIG = """
#include <stdio.h>
int g(n) { char a[20000]; a[0] = n; a[19999] = n + 1; return (a[0] + a[19999]); }
int f() { char a[7000]; a[0] = 3; a[6999] = 4; return (a[0] + a[6999] + g(5)); }
int main() { printf("%d\\n", f()); return (0); }
"""


def test_large_frames(lib, tmp_path):
    """c1 touches a frame of more than a page from the top, or the first access jumps over the warning page of the
    stack and ends the program (make and its 7000 byte lines)"""
    path = lib.program("big", {"big.c": BIG})
    assert libcutil.run(path, tmp_path) == (0, "18\n")
    # counter-check: the same code without the probes
    c = tmp_path / "bare.c"
    c.write_text(BIG, encoding="ascii")
    text = tc.compile(str(c), str(tmp_path / "s"), lib.tools, opt=True, stop="s").path
    with open(text, encoding="ascii") as f:
        lines = f.read().split("\n")
    bare = [l for l in lines if not l.startswith("ld\tr0,%")]
    assert len(lines) - len(bare) >= 5
    s = tmp_path / "bare.s"
    s.write_text("\n".join(bare), encoding="ascii")
    path = tc.link([tc.compile(str(s), str(tmp_path / "o"), lib.tools).path], str(tmp_path / "bare"), lib.tools,
                   separate=True).path
    run = tmp_path / "run"
    run.mkdir()
    assert libcutil.run(path, run)[0] == 128 + 11
