"""The as of BSD 8000 (plan M1.1b): names of 32 characters, the string table, relocation, directives, options,
messages; and the same objects as the seed as for the output of our compiler."""
import concurrent.futures
import glob
import os
import re
import subprocess

import pytest

import aout
import asutil
import c1util
import tc
from asutil import assemble, compare, function, module, names, ok
from objutil import A, B, D, T, U, X

pytestmark = pytest.mark.system


@pytest.fixture
def run(newas, tmp_path):
    count = [0]

    def go(text, *args, **kw):
        count[0] += 1
        return assemble(newas, tmp_path / str(count[0]), text, *args, **kw)

    return go


def sym(o, name):
    s = o.symbol(name)
    assert s is not None, names(o)
    return s


# ---- names and the string table

def common(*pairs):
    return "".join("X\t%s\t%s\n" % p for p in pairs)


@pytest.mark.parametrize("length", [8, 9, 31, 32])
def test_names_that_differ_only_at_their_last_character(run, length):
    a, b = ("_" + "n" * (length - 2) + c for c in "ab")
    o = ok(run(module(common((a, "W"), (b, "long")))))
    assert (sym(o, a).value, sym(o, b).value) == (2, 4)


def test_names_are_cut_to_32_characters(run):
    long_a, long_b = ("_" + "n" * 31 + c for c in "ab")       # differ at character 33
    o = ok(run(module(common((long_a, "W")), body=function("_main", "call\t%s\ncall\t%s\nret\n" % (long_a, long_b)))))
    cut = long_a[:32]
    assert [n for n in names(o) if n.startswith("_n")] == [cut]
    text = aout.words(o.text)
    number = [s.name for s in o.symbols].index(cut)
    assert aout.words(o.text)[0] == 0x5f00 and [w for w in o.trel if w] == [aout.reloc(aout.R_EXT, number)] * 2, text


def test_a_token_longer_than_the_buffer(run):
    name = "_" + "t" * 1000
    o = ok(run(module(common((name, "W")))))
    assert names(o).count(name[:32]) == 1


def test_no_symbol_but_the_module(run):
    r = run(module())
    # the name of the module is no symbol; the string table is there even when it is empty
    assert ok(r).symbols == [] and r.read("a.o")[-4:] == b"\0\0\0\x04"


def test_one_symbol(run):
    r = run(module(common(("_one", "W"))))
    o = ok(r)
    assert names(o) == ["_one"] and r.read("a.o")[-9:] == b"\0\0\0\x09_one\0"


def test_local_labels_and_generic_names(run):
    body = function("_f", "~x:=r13\nL1:\njp\tL2\nL2:\njp\tL1\nret\n") + function("_g", "~x:=r12\nL3:\njr\tL3\nret\n")
    o = ok(run(module(body=body)))
    # the register variables of c1 lose their "~"
    assert [s.value for s in o.symbols if s.name == "x"] == [13, 12]
    assert (sym(o, "L1").type, sym(o, "L1").value, sym(o, "L2").value) == (T, 0, 4)


# ---- relocation

C_RELOC = """extern int ext;
int d = 1;
static int b;
int *pe = &ext, *pd = &d, *pb = &b, (*pt)() = 0;
int f() { extern int g(); pt = g; ext = 1; d = 2; b = 3; return(f()); }
"""


def test_every_segment(c1tools, tmp_path):
    source = c1util.write(tmp_path, {"t.c": C_RELOC})[0]
    r = tc.compile(source, str(tmp_path), c1tools)
    o = aout.read(open(r.path, "rb").read())
    assert aout.check(r.path) == []
    number = {s.name: k for k, s in enumerate(o.symbols)}
    used = [w for w in o.trel + o.drel if w]
    segments = {w & aout.R_SEG for w in used}
    assert segments == {aout.R_TEXT, aout.R_DATA, aout.R_BSS, aout.R_EXT}, segments
    assert aout.reloc(aout.R_EXT, number["_ext"]) in o.drel and aout.reloc(aout.R_EXT, number["_g"]) in o.trel
    assert aout.reloc(aout.R_DATA) in o.drel and aout.reloc(aout.R_BSS) in o.drel


def test_text_relocation(run):
    o = ok(run(module(body=function("_main", "ld\tr2,#L1\nL1:\nret\n"))))
    assert [w for w in o.trel if w] == [aout.reloc(aout.R_TEXT)] and aout.words(o.text)[1] == 4


def test_ldr_with_an_external_address(seedtools, newas, tmp_path):
    """as the seed as does it: no pc bit (no compiler writes this form)"""
    text = module(common(("_x", "W")), body=function("_main", "ldr\tr2,_x\nret\n"))
    want, got = asutil.both(seedtools.as_, newas, tmp_path, text.encode())
    assert compare(want, got) is None
    o = aout.read(got)
    assert [w for w in o.trel if w] == [aout.reloc(aout.R_EXT, [s.name for s in o.symbols].index("_x"))]


def test_common_bss_and_globals(c1tools, seedtools, newas, tmp_path):
    source = c1util.write(tmp_path, {"t.c": "int com; long arr[100]; static char s[7]; char gl[3] = \"ab\";\n"
                                            "char *p = s;\n"})[0]
    r = tc.compile(source, str(tmp_path), c1tools)
    o = aout.read(open(r.path, "rb").read())
    assert (sym(o, "_com").type, sym(o, "_com").value) == (X | U, 2)
    assert (sym(o, "_arr").type, sym(o, "_arr").value) == (X | U, 400)
    assert sym(o, "_gl").type == X | D and o.bss >= 7


# ---- the same objects as the seed as

def corpus():
    """-> [(source, extra arguments of compile)]: compiler, tools and a part of the kernel"""
    out = [(os.path.join(tc.CCOM, m), dict(defines=["z8001"])) for m in ("c00.c", "c01.c", "c04.c")]
    out += [(os.path.join(tc.C2DIR, m), dict(defines=["z8001"], includes=[tc.C2DIR] if "/" in m else []))
            for m in tc.C2_MODULES]
    return out


def test_the_corpus_of_the_compiler(c1tools, seedtools, newas, tmp_path):
    """what c1 and c2 write, the data tables of c1, the run-time routines"""
    import kprobe
    files = []
    for k, (source, kw) in enumerate(corpus()):
        r = tc.compile(source, str(tmp_path / "c" / str(k)), c1tools, stop="s", opt=k % 2 == 1, **kw)
        files.append(r.path)
    for name in tc.CPP_MODULES[:3] + tc.TOOLS["ld"][0][:1]:
        options = tc.tool_options("ld", c1tools) if "ld" in name else \
            dict(defines=tc.CPP_DEFINES, includes=[tc.CPPDIR] + tc.cpp_includes(c1tools))
        # optimized: without c2 the seed as cannot hold the symbols of cpp.c and ld.c even without debug lines
        files.append(tc.compile(os.path.join(tc.SRC, name), str(tmp_path / "d" / os.path.dirname(name)), c1tools,
                                stop="s", opt=True, **options).path)
    ktools = kprobe.toolset()
    # files without two names equal in 8 characters (tty.c has _hostname and _hostnamelen, which the seed as merges)
    for name in ("sys/kern_prot.c", "sys/kern_exec.c", "sys/ufs_bio.c"):
        i = kprobe.preprocess(name, str(tmp_path / "k" / (os.path.basename(name)[:-2] + ".i")), ktools)
        files.append(tc.compile(i, str(tmp_path / "k"), ktools, stop="s").path)
    # the run time routines and the assembler of the libc (z8001/crt, csu, gen, sys, stdio)
    # not the two with names that are equal in 8 characters, which the seed as merges (module rollback_ and rollback,
    # _longjmp and _longjmperror)
    files += sorted(f for f in glob.glob(os.path.join(tc.Z8001LIB, "*", "*.s"))
                    if os.path.basename(f) not in ("rollback.s", "setjmp.s"))
    generated = str(tmp_path / "table.s")
    tc.build_c1(c1tools, str(tmp_path / "c1"))
    files.append(str(tmp_path / "c1" / "gen" / "table_z8k.s"))

    def one(k):
        with open(files[k], "rb") as f:
            text = f.read()
        want, got = asutil.both(seedtools.as_, newas, tmp_path / "as" / str(k), text)
        return (os.path.basename(files[k]), compare(want, got), len(got))

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        results = list(pool.map(one, range(len(files))))
    assert [r for r in results if r[1]] == []
    assert len(results) >= 20 and sum(r[2] for r in results) > 100000


# ---- programs

LONG_NAMES = {
    "a.c": "int a_rather_long_name_number_one = 7;\nint a_rather_long_name_number_two = 5;\n"
           "a_function_with_a_long_name_x(y) { return(y + a_rather_long_name_number_one); }\n"
           "a_function_with_a_long_name_y(y) { return(y + a_rather_long_name_number_two); }\n",
    "b.c": '#include <stdio.h>\nmain() { printf("%d %d\\n", a_function_with_a_long_name_x(1), '
           "a_function_with_a_long_name_y(1)); }\n",
}


@pytest.mark.parametrize("opt", [False, True])
def test_long_names_run(c1tools, tmp_path, opt):
    assert c1util.run(c1util.build(c1tools, tmp_path, LONG_NAMES, opt=opt), tmp_path) == "8 6\n"


def test_names_of_the_seed_library_longer_than_8(c1tools, tmp_path):
    files = {"t.c": '#include <stdio.h>\n#include <pwd.h>\nstruct passwd *getpwnam();\n'
                    'main() { printf("%d\\n", getpwnam("no such user") == 0); }\n'}
    assert c1util.run(c1util.build(c1tools, tmp_path, files), tmp_path) == "1\n"


def test_the_table_of_long_names_is_that_of_the_library(seed):
    """each old name of the table is a symbol of the seed libc or of crt0"""
    found = set()
    with open(seed.libc, "rb") as f:
        members = aout.read_archive(f.read())
    for m in members:
        if m.data[:1] == b"\xe8":
            found |= {s.name for s in aout.read(m.data, seed=True).symbols if s.type & X}
    with open(seed.crt0, "rb") as f:
        found |= {s.name for s in aout.read(f.read(), seed=True).symbols if s.type & X}
    table = __import__("objconv").read_table(tc.LONGNAMES)
    __import__("objconv").check_table(table)
    assert sorted(set(table) - found) == []


def test_a_new_as_needs_the_new_ld(c1tools, tmp_path):
    with pytest.raises(tc.ToolError, match="need the new ld"):
        tc.link([], str(tmp_path / "a.out"), c1tools.replace(newld=None))
    with pytest.raises(tc.ToolError, match="needs the new ld"):
        tc.Toolset.stage1(newld=False, newas=True)


# ---- options

def test_output_name_and_default(run):
    r = run(module(common(("_a", "W"))), "-u", "a.s")
    assert names(ok(r, "a.out")) == ["_a"]
    assert names(ok(run(module(common(("_a", "W"))), "-u", "-o", "other.o", "a.s"), "other.o")) == ["_a"]


@pytest.mark.parametrize("flag", ["-u", "-", "-V"])
def test_flags(run, flag):
    text = module(body=function("_main", "call\t_nowhere\nret\n"))
    r = run(text, flag, "-o", "a.o", "a.s")
    if flag == "-V":            # accepted and ignored: the symbol is still undefined
        assert r.status == 2 and "undefined symbol _nowhere" in r.output
    else:
        assert sym(ok(r), "_nowhere").type == X | U


def test_several_files_are_one_text(run):
    text = module(common(("_a", "W")), body=function("_main", "call\t_a\nret\n"))
    one = run(text)
    k = text.index("I\n")
    split = run({"one.s": text[:k], "two.s": text[k:k + 2].rstrip("\n"), "three.s": text[k + 2:]},
                "-u", "-o", "a.o", "one.s", "two.s", "three.s")
    assert ok(one) and split.status == 0 and split.read("a.o") == one.read("a.o")


@pytest.mark.parametrize("args", [["-u", "-o", "a.o"], ["-u", "-o", "a.o", "--"]])
def test_standard_input(newas, tmp_path, args):
    text = module(common(("_a", "W")), body=function("_main", "call\t_a\nret\n"))
    r = assemble(newas, tmp_path / "f", text)
    d = tmp_path / "in"
    d.mkdir()
    p = subprocess.run([tc.m8krun.program(), "-m", "/w=" + str(d), "--", newas] + args, cwd=d, input=text.encode(),
                       capture_output=True, timeout=60)
    assert p.returncode == 0 and p.stdout == b"" and (d / "a.o").read_bytes() == r.read("a.o")


def test_mode_of_the_output(run):
    plain = run(module(body=function("_main", "L1:\njp\tL1\n")))
    ok(plain)
    assert plain.executable("a.o")
    external = run(module(common(("_x", "W")), body=function("_main", "call\t_x\n")))
    ok(external)
    assert not external.executable("a.o")


# ---- messages and exit status

def test_undefined_symbol_without_u(run):
    r = run(module(body=function("_main", "call\t_nowhere\nret\n")), "-o", "a.o", "a.s")
    assert r.status == 2 and r.output.startswith("a.s\nu ") and "undefined symbol _nowhere" in r.output
    assert not r.executable("a.o")


@pytest.mark.parametrize("body, letter, message", [
    ("ld\t@r2\n", "a", "illegal number or type of operands"),
    ("foo\tr1\n", "x", "syntax error"),
    ("ret\nfoo\tr1\n", "x", "syntax error"),
    ("L1:\njr\tL2\n$REL\t$+%200\nL2:\nret\n", "b", "ILLEGAL VALUE"),
])
def test_errors(run, seedtools, tmp_path, body, letter, message):
    text = module(body=function("_main", body))
    seed = assemble(seedtools.as_, tmp_path / "seed", text)
    want = int(re.search(r"line: (\d+)\.", seed.output).group(1))
    r = run(text)
    assert r.status == 2 and message in r.output, (r.status, r.output)
    first = r.output.split("\n")
    assert first[0] == "a.s" and first[1].startswith(letter + " "), r.output
    assert int(first[1].split()[1]) == want, (r.output, seed.output)
    assert not r.executable("a.o")
    if letter == "x":       # an error of pass 1: there is no pass 2
        assert r.read("a.o") == b""


def test_the_line_of_the_second_file(run):
    r = run({"one.s": HEAD_ONLY, "two.s": "I\nG\t_main\tPR\n~~main:\nE\nld\t@r2\nend _main\nend c_\n"},
            "-u", "-o", "a.o", "one.s", "two.s")
    assert r.status == 2 and r.output.startswith("two.s\na 0005\t"), r.output


HEAD_ONLY = asutil.HEAD


@pytest.mark.parametrize("body, message", [("! never closed\n", "comment not closed"),
                                           ("G\t_a\tA[%4 B] := 'ab", "string not closed")])
def test_end_of_file_inside(run, body, message):
    r = run(asutil.HEAD + body)
    assert r.status == 2 and message in r.output, r.output


@pytest.mark.parametrize("text", ["", "c_ module\n", "junk\n"])
def test_no_module(run, text):
    r = run(text)
    assert r.status == 2 and "syntax error" in r.output


def test_missing_file(run):
    r = run(module(), "-u", "-o", "a.o", "a.s", "no.s")
    assert r.status == 2 and r.output == "no.s?\n" and not r.exists("a.o")


def test_output_that_cannot_be_made(run):
    r = run(module(), "-u", "-o", "nodir/a.o", "a.s")
    assert r.status == 2 and r.output == "nodir/a.o?\n"


def test_switch_with_values_of_the_upper_half(c1tools, tmp_path):
    """the hash switch of c1 divides the value as unsigned; the scanner of as has such a switch"""
    values = [0, -1, 512, 296, 2048, 321, 257, 259, 81, 17, 19, 1024, -32767, 1, 3, -2, 65, 71, 79, 32]
    cases = "".join("case %d: return(%d);\n" % (v, k + 1) for k, v in enumerate(values))
    source = ("f(c) { switch (c) {\n%sdefault: return(99); } }\nint v[] = { %s };\n"
              'main() { int i; for (i = 0; i < %d; i++) printf("%%d ", f(v[i])); printf("\\n"); }\n'
              % (cases, ",".join(map(str, values + [7])), len(values) + 1))
    program = c1util.build(c1tools, tmp_path, {"t.c": source})
    want = "".join("%d " % (k + 1) for k in range(len(values))) + "99 \n"
    assert c1util.run(program, tmp_path) == want


def test_c2_does_the_same_with_long_names(c1tools, tmp_path):
    """c2 remembers what registers hold as operand texts such as "#%3EA+name": longer than a name, and nothing is
    lost"""
    source = ("struct s { char pad[1000]; int x, y; } %s, %s; int *r[4];\n"
              "f() { r[0] = &%s.y; r[1] = &%s.y; r[2] = &%s.y; r[3] = &%s.y; }\n"
              'main() { %s.y = 2; %s.y = 4; f(); printf("%%d%%d%%d%%d\\n", *r[0], *r[1], *r[2], *r[3]); }\n')
    texts = {}
    for who, (a, b) in (("long", ("g" * 30 + c for c in "ab")), ("short", ("ga", "gb"))):
        text = source % (a, b, a, a, b, b, a, b)
        d = tmp_path / who
        assert c1util.run(c1util.build(c1tools, d, {"t.c": text}, opt=True), d) == "2244\n"
        texts[who] = c1util.assembler(c1tools, d / "s", text, opt=True).replace(a, "ga").replace(b, "gb")
    assert texts["long"] == texts["short"]
