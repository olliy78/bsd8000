"""c0 with -Dz8001 (doc/ccom.md, section 5): frame, register variables, char arguments, order of evaluation; and the
proof that without z8001 the text of c0 is the original one."""
import os
import re
import subprocess

import pytest

import c0util
import ircode
import tc

CCOM = "usr/src/lib/ccom/"
C2 = "usr/src/lib/c2/"
FILES = [CCOM + n for n in tc.C0_MODULES]
CHAR, UNCHAR, PTR = 1, 8, 0o20
AUTO, STATIC, REG = 11, 13, 14


@pytest.fixture(scope="session")
def pdp11(seed):
    """c0 without z8001"""
    return seed.replace(c0=tc.build_c0(seed, z8001=False))


def records(tools, tmp_path, text, **kw):
    return ircode.decode(c0util.code(c0util.run(tools, str(tmp_path), text, **kw))[0])


def names(recs):
    """-> {name: offset or register} from the symbol records"""
    return {r[1]: r[2] - (r[2] > 0x7fff) * 0x10000 for r in recs if r[0] in ("ANAME", "RNAME")}


# ---- unchanged for the PDP-11

def preprocessed(read, name):
    """the text of a module without z8001, as the C preprocessor of the host sees it"""
    text = read(name)
    for h, where in (("c0.h", CCOM), ("c1.h", CCOM), ("c2.h", C2), ("cpp.h", "usr/src/lib/cpp/")):
        if '#include "%s"' % h in text:
            text = text.replace('#include "%s"' % h, read(where + h))
    text = re.sub(r'^#\s*include\s*[<"].*$', "", text, flags=re.M)
    r = subprocess.run(["cc", "-E", "-P", "-w", "-traditional-cpp", "-xc", "-"], input=text.encode("latin-1"),
                       capture_output=True, check=True)
    return b"".join(r.stdout.split())


# a change for every machine: the C text relied on the order of evaluation of the PDP-11 compiler
OLD_FSEL = """		if (p2->t.tr1->n.hflag&FFIELD)
			*cp++ = block(FSEL, UNSIGN, (int *)NULL, (union str *)NULL, 
			    *--cp, p2->t.tr1->n.hstrp);
"""
NEW_FSEL = """		if (p2->t.tr1->n.hflag&FFIELD) {
			p1 = *--cp;
			*cp++ = block(FSEL, UNSIGN, (int *)NULL, (union str *)NULL, 
			    p1, p2->t.tr1->n.hstrp);
		}
"""


def original(name):
    text = subprocess.run(["git", "-C", tc.env.ROOT, "show", "pl500:" + name], capture_output=True, check=True).stdout.decode("latin-1")
    if name.endswith("/c01.c"):
        assert text.count(OLD_FSEL) == 1
        text = text.replace(OLD_FSEL, NEW_FSEL)
    return text


def ours(name):
    with open(os.path.join(tc.env.ROOT, name), encoding="latin-1") as f:
        return f.read()


C1_FILES = [CCOM + n for n in tc.C1_MODULES]
C2_FILES = [C2 + n for n in ("c20.c", "c21.c")]


CPP_FILES = ["usr/src/lib/cpp/" + n for n in ("cpp.c", "cpc.c", "token.c")] + ["usr/src/bin/cc.c"]


# the object file tools (M1.1); "usr/src/bin/ld/ld.c" and friends
TOOL_FILES = ["usr/src/bin/" + n for n in ("ld/ld.c", "nm/nm.c", "ar/archive.c", "ar/extract.c")]


@pytest.mark.parametrize("name", FILES + C1_FILES + C2_FILES + CPP_FILES + TOOL_FILES, ids=os.path.basename)
def test_text_without_z8001_is_the_original(name):
    a, b = preprocessed(original, name), preprocessed(ours, name)
    assert len(a) > 900 and a == b


def test_exec_h_without_z8001_is_the_original():
    name = "usr/src/sys/h/exec.h"
    used = "\nA_MAGIC1 A_MAGIC2 A_MAGIC3 A_MAGIC4 A_MAGIC5 A_MAGIC6\n"     # the numbers are only in #define lines
    a = preprocessed(lambda n: original(n) + used, name)
    assert a.endswith(b"040704100411040504300431") and a == preprocessed(lambda n: ours(n) + used, name)


def test_the_comparison_sees_a_change():
    name = CCOM + "c03.c"
    assert preprocessed(original, name) != preprocessed(lambda n: ours(n).replace("regvar<REGMIN", "regvar<=REGMIN"), name)


# ---- frame

def test_first_automatic_variable(stage1, pdp11, tmp_path):
    """Z8001: r8 to r13 are saved at -12(fp) and up, so the first int is at -14"""
    text = "f(){ int a, b; char c; long l; a = b; c = 1; l = 2; }\n"
    assert names(records(stage1, tmp_path / "z", text)) == {"_a": -14, "_b": -16, "_c": -18, "_l": -22}
    assert names(records(pdp11, tmp_path / "p", text)) == {"_a": -10, "_b": -12, "_c": -14, "_l": -18}


@pytest.mark.parametrize("decl, size", [("", 0), ("int a;", 2), ("char x[5]; int a;", 8), ("struct { long l[3]; } s;", 12)])
def test_stack_request_counts_only_the_variables(stage1, tmp_path, decl, size):
    assert [r[1] for r in records(stage1, tmp_path, "f(){ %s }\n" % decl) if r[0] == "SETSTK"] == [size]


# ---- register variables

def test_register_variables(stage1, tmp_path):
    decl = "".join("register int r%d; " % i for i in range(8))
    recs = records(stage1, tmp_path, "f(){ %s { register char *p; p = 0; } r0 = r7; }\n" % decl)
    n = names(recs)
    assert [n["_r%d" % i] for i in range(6)] == [13, 12, 11, 10, 9, 8]      # r13 down to r8
    assert n["_r6"] == -14 and n["_r7"] == -16 and n["_p"] == -18           # then automatic ones
    assert not any(r[0] == "SETREG" for r in recs)


def test_register_is_free_again_after_a_block(stage1, tmp_path):
    n = names(records(stage1, tmp_path, "f(){ { register a; a = 0; } { register *b; b = 0; } }\n"))
    assert n == {"_a": 13, "_b": 13}


def test_register_variables_of_the_pdp11(pdp11, tmp_path):
    recs = records(pdp11, tmp_path, "f(){ register a, b, c, d; a = b = c = d; }\n")
    assert names(recs) == {"_a": 4, "_b": 3, "_c": 2, "_d": -10}
    assert any(r[0] == "SETREG" for r in recs)


def test_register_arguments_are_copied(stage1, tmp_path):
    """the copy reads the argument in its place: int at 4(fp), pointer at 6(fp)"""
    recs = records(stage1, tmp_path, "f(a, p) register a; register char *p; { a = *p; }\n")
    assert names(recs) == {"_a": 13, "_p": 12}
    for typ, reg, offset in ((0, 13, 4), (PTR | CHAR, 12, 6)):
        i = recs.index(("NAME", typ, REG, reg))
        assert recs[i + 1:i + 3] == [("NAME", typ, AUTO, offset), ("ASSIGN", typ)]


# ---- char arguments: low byte of a word, that is the second byte

@pytest.mark.parametrize("head", ["f(a, c, u, b) int a; char c; unsigned char u; int b;",
                                  "f(a, c, u, b) register a; register char c; unsigned char u; int b;",
                                  "f(int a, char c, unsigned char u, int b)"])
def test_char_arguments(stage1, tmp_path, head):
    n = names(records(stage1, tmp_path, head + " { a = c + u + b; }\n"))
    assert (n["_c"], n["_u"], n["_b"]) == (7, 9, 10)
    assert n["_a"] == (13 if "register" in head else 4)


def test_char_pointer_and_array_arguments_stay_even(stage1, tmp_path):
    assert names(records(stage1, tmp_path, "f(p, a, c) char *p, a[]; char c; { c = *p + a[1]; }\n")) == {"_p": 4, "_a": 6, "_c": 9}


# ---- order of evaluation in the C text of c0 (*cp++ = block(..., *--cp, ...))

@pytest.mark.parametrize("machine", ["stage1", "pdp11"])
def test_bit_field(request, tmp_path, machine):
    recs = records(request.getfixturevalue(machine), tmp_path,
                   "struct { int w; unsigned a:3, b:5; } s; f(){ int i; i = s.b; }\n")
    at = next(i for i, r in enumerate(recs) if r[0] == "FSEL")
    assert recs[at][2:] == (3, 5)                               # offset, width
    assert recs[at - 1][0] == "STAR" and recs[at + 1][0] == "ASSIGN"
