"""c0 of 2.11BSD (stage 1): what it accepts, what it rejects and where, and what it writes."""
import pytest

import c0util
import tc

GOOD = {
    "plain": "int a[10];\nmain(c, v) char **v; { register int i; for (i = 0; i < 10; i++) a[i] = i * c; return(a[9]); }\n",
    "struct": "struct p { int x; long y; };\nstruct p q, *r;\nlong f() { r = &q; return(r->y + q.x); }\n",
    "switch": 'f(c) { switch (c) { case 1: return(2); case 3: return(4); default: return("no"[0]); } }\n',
    "void": "void g() { return; }\nint h() { g(); return(0); }\n",
    "types": "unsigned char uc;\nunsigned long ul;\nf() { ul = ul / uc + (ul >> 3); uc++; return(ul > 70000L); }\n",
    "proto": "int f(int a, char *b);\nmain() { char *p; return(f(1, p)); }\nint f(int a, char *b) { return(a + *b); }\n",
    "voidptr": "void *v;\nchar *c;\nf() { v = c; c = v; }\n",
}

BAD = [
    ("syntax", "main() {\n\tint x;\n\tx = ;\n}\n", "t.c:3: Expression syntax"),
    ("undefined", "main() {\n\treturn(y);\n}\n", "t.c:2: y undefined"),
    ("type", "struct s { int a; } v;\nint i;\nf() {\n\ti = v;\n}\n", "t.c:4: "),
    ("void_value", "void g();\nint i;\nf() {\n\ti = g();\n}\n", "t.c:4: "),
    ("redeclared", "int i;\nchar i;\n", "t.c:2: i redeclared"),
    ("proto_count", "int f(int a, int b);\nmain() {\n\tf(1);\n}\n", "t.c:3: call does not match prototype"),
    ("proto_more", "int f(int a);\nmain() {\n\tf(1, 2);\n}\n", "t.c:3: call does not match prototype"),
    ("proto_redecl", "int f(int a);\nint f(long a);\n", "t.c:2: f redeclared"),
    # comments are the business of cpp; c0 itself sees an open string
    ("unterminated", 'int i;\nchar *p = "open;\n', "t.c:2: Nonterminated string"),
]


@pytest.mark.parametrize("name", sorted(GOOD))
def test_accepts(stage1, tmp_path, name):
    r = c0util.run(stage1, str(tmp_path), GOOD[name])
    intermediate, _ = c0util.code(r)
    assert r.messages == "", r.messages
    assert len(intermediate) > 20 and intermediate.endswith(b"\x00\xfe")       # EOFC closes the file


def test_string_goes_to_the_second_file(stage1, tmp_path):
    intermediate, strings = c0util.code(c0util.run(stage1, str(tmp_path), 'char *p = "Zebra";\n'))
    wanted = b"".join(bytes([c, 0]) for c in b"Zebra")
    assert wanted in strings.replace(b"\x01\x00", b"") and wanted not in intermediate.replace(b"\x01\x00", b"")


@pytest.mark.parametrize("name,text,message", BAD, ids=[b[0] for b in BAD])
def test_rejects(stage1, tmp_path, name, text, message):
    with pytest.raises(tc.ToolError) as e:
        c0util.run(stage1, str(tmp_path), text)
    assert e.value.passname == "c0" and e.value.status == 1, str(e.value)
    assert message in e.value.output, e.value.output


def test_line_and_file_of_a_header(stage1, tmp_path):
    (tmp_path / "bad.h").write_text("\nint x = ;\n")
    with pytest.raises(tc.ToolError) as e:
        c0util.run(stage1, str(tmp_path), '#include "bad.h"\n')
    assert "bad.h:2: " in e.value.output, e.value.output


def test_warning_keeps_status_0(stage1, tmp_path):
    r = c0util.run(stage1, str(tmp_path), "int i; char *p;\nf() { i = p; }\n")
    assert "t.c:2: warning: illegal combination of pointer and integer" in r.messages
    quiet = c0util.run(stage1, str(tmp_path / "w"), "int i; char *p;\nf() { i = p; }\n", c0_options=["-w"])
    assert quiet.messages == ""


@pytest.mark.parametrize("decl,size", [
    ("char", 1), ("unsigned char", 1), ("int", 2), ("unsigned", 2), ("char *", 2), ("void *", 2), ("long", 4),
    ("unsigned long", 4), ("float", 4), ("double", 8),
])
def test_sizes_of_types(stage1, tmp_path, decl, size):
    assert c0util.constant(stage1, str(tmp_path), "sizeof(%s)" % decl)[2] == size


def check_long_names(tools, directory):
    """names that differ only at character 9 are two objects; only 32 characters count"""
    r = c0util.run(tools, directory + "/nine", "int abcdefgh1;\nchar abcdefgh2;\nf() { abcdefgh1 = abcdefgh2; }\n")
    intermediate = c0util.code(r)[0]
    assert b"_abcdefgh1\0" in intermediate and b"_abcdefgh2\0" in intermediate
    stem = "n" * 32                                        # the names differ at character 33
    with pytest.raises(tc.ToolError) as e:
        c0util.run(tools, directory + "/equal", "int %sx;\nchar %sy;\n" % (stem, stem))
    assert "redeclared" in e.value.output


def test_long_names(stage1, tmp_path):
    check_long_names(stage1, str(tmp_path))


def test_externals_are_written_with_31_characters(stage1, tmp_path):
    """c0 tells names apart by 32 characters, but writes "_" and at most 31 of them (outcode "S", MAXCPS-1): externals
    that differ only at character 32 are two names for c0 and one for the linker.  Known limit of the original."""
    stem = "n" * 31
    intermediate = c0util.code(c0util.run(stage1, str(tmp_path), "int %sx;\nint %sy;\n" % (stem, stem)))[0]
    assert intermediate.count(b"_" + stem.encode() + b"\0") >= 2
    assert stem.encode() + b"x" not in intermediate


@pytest.mark.system
def test_counter_check_maxcps_8(seed, tmp_path):
    """counter-check: a c0 built with names of 8 characters fails the test of the long names"""
    broken = seed.replace(c0=tc.build_c0(seed, outdir=str(tmp_path / "c0"), opt=False,
                                         edits={"c0.h": [("#define\tMAXCPS\t32", "#define\tMAXCPS\t8")]}))
    with pytest.raises((AssertionError, tc.ToolError)):
        check_long_names(broken, str(tmp_path / "t"))
