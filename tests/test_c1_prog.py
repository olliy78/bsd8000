"""Whole programs compiled with stage 1 (tests/data/c1: the program and its expected output, checked by hand): data
and initialisers, control flow and calls, structures, floating point, long operators that run out of registers."""
import os
import re

import pytest

import c1util
import tc

pytestmark = pytest.mark.system
DATA = os.path.join(tc.env.ROOT, "tests", "data", "c1")
PROGRAMS = ("data", "control", "structs", "longops")


def text(name):
    with open(os.path.join(DATA, name), encoding="ascii") as f:
        return f.read()


@pytest.mark.parametrize("name", PROGRAMS)
def test_program(c1tools, tmp_path, name):
    assert c1util.compile_and_run(c1tools, tmp_path, text(name + ".c")) == text(name + ".out")


@pytest.mark.parametrize("name", PROGRAMS)
def test_program_optimized(c1tools, tmp_path, name):
    assert c1util.compile_and_run(c1tools, tmp_path, text(name + ".c"), opt=True) == text(name + ".out")


def body(tools, tmp_path, source):
    return c1util.function(c1util.assembler(tools, tmp_path, source), "f")


@pytest.mark.parametrize("source", [
    "f(p) char *p; { if (*p == 'a') g(); }",
    "f(p) char *p; { while (*p++) g(); }",
    "char c, d; f() { c = d; if (c) g(); }",
    "char c; f() { c++; c = 0; c += 3; }",
])
def test_no_needless_sign_extension(c1tools, tmp_path, source):
    assert not [l for l in body(c1tools, tmp_path, source) if l.startswith("exts")]


@pytest.mark.xfail(reason="truth() widens the value of an assignment to test it, even where the lvalue is a raw "
                           "byte (known gap, M0.4 report)", strict=True)
def test_no_needless_sign_extension_of_an_assignment(c1tools, tmp_path):
    source = "f(p, q) char *p, *q; { while (*p++ = *q++) ; }"
    assert not [l for l in body(c1tools, tmp_path, source) if l.startswith("exts")]


def test_char_in_arithmetic_is_sign_extended(c1tools, tmp_path):
    assert [l for l in body(c1tools, tmp_path, "char c; int i; f() { i = c + 1; }") if l.startswith("extsb")]


@pytest.mark.parametrize("source", [
    "unsigned u; f() { g(u / 8, u % 8); u /= 16; u %= 4; u *= 32; }",
])
def test_powers_of_two(c1tools, tmp_path, source):
    lines = body(c1tools, tmp_path, source)
    assert not [l for l in lines if re.match(r"(div|mult)|call\t_u", l)], "\n".join(lines)


NAMES = """int abcdefg_one = 1;
int abcdefg_two;
static int local = 2;
twice(x) { return(2 * x); }
main() { extern int abcdefh; printf("%d\\n", twice(abcdefg_one + local)); }
"""


def test_name_collisions_are_reported(c1tools, tmp_path):
    """the seed as keeps 8 characters of external names with the "_": two names that become equal are reported"""
    source = c1util.write(tmp_path, {"t.c": NAMES})[0]
    r = tc.compile(source, str(tmp_path / "out"), c1tools, stop="c0")
    assert tc.name_collisions([r.path]) == [("_abcdefg", ["_abcdefg_one", "_abcdefg_two"])]
    assert tc.name_collisions([r.path], length=32) == []


def test_long_names_link(c1tools, tmp_path):
    files = {"a.c": "int a_rather_long_name = 7;\nanother_long_function(x) { return(x + a_rather_long_name); }\n",
             "b.c": 'main() { printf("%d\\n", another_long_function(1)); }\n'}
    assert c1util.run(c1util.build(c1tools, tmp_path, files), tmp_path) == "8\n"


def test_too_complicated_is_an_error(c1tools, tmp_path):
    """the message and the exit status of PL500 when registers run out and there is no other way"""
    source = "f() { long v[3], w[3]; int k, j; g((long)((v[k] & w[j]) ? 1 : 0)); }"
    with pytest.raises(tc.ToolError) as e:
        c1util.assembler(c1tools, tmp_path, source)
    assert e.value.passname == "c1" and e.value.status == 1
    assert "Register overflow: simplify expression" in e.value.output


def test_strings_behind_declarations(c1tools, tmp_path):
    """string constants of a module whose last items are uninitialized variables (sys/conf/param.c)"""
    source = """struct m { int a, b; } tab[24];
struct x { struct m *a, *b; char *n; } mm[1] = { tab, &tab[24], "coremap", };
int last[4];
main() { printf("%s %d %d\\n", mm[0].n, (mm[0].b - mm[0].a), last[3]); }
"""
    alone = source[:source.index("main")]
    assert c1util.run(c1util.build(c1tools, tmp_path, {"t.c": source}), tmp_path) == "coremap 24 0\n"
    files = {"a.c": alone, "b.c": """extern struct x { char *a, *b, *n; } mm[];
main() { printf("%s %d\\n", mm[0].n, mm[0].b - mm[0].a); }
"""}
    d = tmp_path / "two"
    d.mkdir()
    assert c1util.run(c1util.build(c1tools, d, files), d) == "coremap 96\n"
