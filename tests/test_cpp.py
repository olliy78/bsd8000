"""cpp of 2.11BSD on the Z8001 (plan M1.0): names, macros, conditions, includes, options, buffer borders, messages.
The check_*() functions are also run on deliberately broken builds (test_cpp_counter.py)."""
import os

import pytest

import cpputil


@pytest.fixture(scope="session")
def cpp(c1tools):
    """the cpp of stage 1, compiled from its own preprocessed text"""
    return c1tools.cpp


# ---- names

def check_long_names(cpp, d):
    for length in (9, 32, 63):
        a, b = "n" * (length - 1) + "a", "n" * (length - 1) + "b"
        text = "#define %s 1\n#define %s 2\n%s %s\n" % (a, b, a, b)
        assert cpputil.out(cpp, d, text) == "1 2", length
        assert cpputil.out(cpp, d, "#define %s 1\n#ifdef %s\ny\n#else\nn\n#endif\n" % (a, b)) == "n", length


def test_names_differ_at_character_9_and_later(cpp, tmp_path):
    check_long_names(cpp, tmp_path)


def test_border_of_the_name_length(cpp, tmp_path):
    """as in PL500: #define keeps 63 characters, so a longer name is defined under its first 63 and never found"""
    a = "a" * 63
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "#define %sx 1\n#define %sy 2\n%sx\n" % (a, a, a)})
    assert status == 0 and "truncating" in output and "redefined" in output
    assert cpputil.tokens(output.encode())[-1] == (a + "x").encode()
    assert cpputil.out(cpp, tmp_path, "#define %s 1\n%s %sx\n" % (a, a, a)).split()[-2:] == ["1", a + "x"]


# ---- macros

@pytest.mark.parametrize("text, want", [
    ("#define f(a, b) a + b\n#define g(x) f(x, f(x, 1))\ng(y)", "y + y + 1"),
    ("#define f(x) x + f(x)\nf(1)", "1 + f ( 1 )"),
    ("#define g h\n#define h g\ng h", "g h"),
    ("#define f(x) g(x)\n#define g(x) f(x)\nf(1)", "f ( 1 )"),
    ("#define f(x) x\n#define A f\nA(1)(2)", "1 ( 2 )"),
    ("#define s(x) #x\ns(a  +  \"b\\n\")", '"a + \\"b\\\\n\\""'),
    ("#define N 5\n#define s(x) #x\n#define xs(x) s(x)\ns(N) xs(N)", '"N" "5"'),
    ("#define N 5\n#define c(a, b) a##b\nc(N, N) c(x, 1)", "NN x1"),
    ("#define v(f, ...) f(__VA_ARGS__)\nv(p, 1, 2)", "p ( 1 , 2 )"),
    ("#define f() z\nf() f", "z f"),
    ("#define f(x) <x>\nf\n(\n1\n)", "< 1 >"),
    ("#define A 1\n#undef A\n#define A 2\nA", "2"),
])
def test_macros(cpp, tmp_path, text, want):
    assert cpputil.out(cpp, tmp_path, text + "\n") == want


def test_traditional_mode(cpp, tmp_path):
    """-t: arguments are replaced inside strings, an empty comment pastes, no __STDC__"""
    text = "#define s(x) \"x\"\n#define c(a, b) a/**/b\ns(y) c(n, 1) __STDC__\n"
    assert cpputil.out(cpp, tmp_path, text, "-t") == '"y" n1 __STDC__'
    assert cpputil.out(cpp, tmp_path, text) == '"x" n 1 1'


# ---- #if

def check_arithmetic(cpp, d):
    true = ["1+2*3 == 7", "10-4-3 == 3", "-7/2 == -3", "-7%2 == -1", "(1<<20) > 5", "0x10000", "65536 != 0",
            "0x10000 ? 1 : 0", "100000L*3 == 300000", "-1 < 0", "-1 > 0U", "0xffffffff + 1 == 0",
            "0xffffffffu/2 == 0x7fffffff", "(-16 >> 2) == -4", "017 == 15", "~0 == -1", "!0 == 1", "1 && 2", "0 || 3",
            "'a' == 97", "'\\n' == 10", "'\\x41' == 65", "'\\101' == 65", "3000000000u > 0", "1 ? 2 : 0", "0 ? 0 : 1",
            "undefined_name == 0", "(1, 1)", "5 >= 5 && 5 <= 5 && 4 != 5", "6 ^ 3 == 5", "(6 & 3) == 2"]
    text = "".join("#if %s\ny%d\n#else\nn%d\n#endif\n" % (e, i, i) for i, e in enumerate(true))
    got = cpputil.out(cpp, d, text).split()
    assert [e for i, e in enumerate(true) if got[i] != "y%d" % i] == []


def test_if_arithmetic_of_32_bits(cpp, tmp_path):
    check_arithmetic(cpp, tmp_path)


def test_defined(cpp, tmp_path):
    text = "#define A\n#if defined A && defined(A) && !defined(B) && !defined B\ny\n#endif\n"
    assert cpputil.out(cpp, tmp_path, text) == "y"
    assert cpputil.out(cpp, tmp_path, "#define E\n#if E + 1\ny\n#endif\n") == "y"


def check_elif(cpp, d):
    chain = "#if X == 1\na\n#elif X == 2\nb\n#elif X == 3\nc\n#else\nd\n#endif\nz\n"
    for x, want in ((1, "a z"), (2, "b z"), (3, "c z"), (4, "d z")):
        assert cpputil.out(cpp, d, chain, "-DX=%d" % x) == want, x


def test_elif(cpp, tmp_path):
    check_elif(cpp, tmp_path)


def test_nested_conditions_and_skipped_text(cpp, tmp_path):
    text = ("#if 0\n#if 1\nbad\n#else\nbad\n#endif\n#error no\n#include <no.h>\n#define A 1\n'unmatched\n\"string\n"
            "/* #endif */\n#elif 1\n#ifdef A\nbad\n#else\n#ifndef A\ngood\n#elif 1\nbad\n#endif\n#endif\n#else\nbad\n#endif\n")
    assert cpputil.out(cpp, tmp_path, text) == "good"


# ---- files and lines

def test_include_search_order(cpp, tmp_path):
    files = {"x.h": "here\n", "i/x.h": "from_i\n", "i/y.h": "y_i\n", "s/y.h": "y_s\n", "s/z.h": "z_s\n",
             "sub/a.h": "#include \"b.h\"\n", "sub/b.h": "beside_a\n", "b.h": "beside_t\n"}
    text = '#include "x.h"\n#include <x.h>\n#include <y.h>\n#include <z.h>\n#include "sub/a.h"\n'
    # -S first on the command line: the -I directories are still searched first
    assert cpputil.out(cpp, tmp_path, text, "-Ss", "-Ii", **files) == "here from_i y_i z_s beside_a"
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "#include <x.h>\n"})
    assert status == 1 and "cannot find 'x.h'" in output


def test_include_by_macro_and_the_system_directory(cpp, tmp_path):
    """/usr/include is searched without any option"""
    os.makedirs(tmp_path / "inc")
    (tmp_path / "inc" / "sys.h").write_text("system\n")
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "#define H <sys.h>\n#include H\n"}, include=str(tmp_path / "inc"))
    assert status == 0 and cpputil.tokens(output.encode()) == [b"system"], output
    assert '"/usr/include/sys.h"' in output


def test_nested_includes(cpp, tmp_path):
    """twelve levels: more than the segments that stay in memory, less than the open files of V7 allow"""
    files = {"h%d.h" % i: "#include \"h%d.h\"\nl%d __LINE__\n" % (i + 1, i) for i in range(1, 12)}
    files["h12.h"] = "l12 __LINE__\n"
    got = cpputil.out(cpp, tmp_path, "#include \"h1.h\"\nend\n", **files)
    assert got == " ".join("l%d %d" % (i, 1 if i == 12 else 2) for i in range(12, 0, -1)) + " end"


def places(output):
    """-> {first word of a line: (file, line number)} as a reader of the line markers counts"""
    found, name, line = {}, None, 0
    for text in output.splitlines():
        if text.startswith("# "):
            line, name = int(text.split()[1]), text.split()[2].strip('"')
            continue
        if text:
            found[text.split()[0]] = (name, line)
        line += 1
    return found


def test_line_markers_and_line(cpp, tmp_path):
    text = 'a __LINE__ __FILE__\n#include "x.h"\nb __LINE__ __FILE__\n#line 100 "o.y"\nc __LINE__ __FILE__\n'
    status, output = cpputil.run(cpp, tmp_path, {"t.c": text, "x.h": "h __LINE__ __FILE__\n"})
    assert status == 0, output
    assert places(output) == {"a": ("t.c", 1), "h": ("x.h", 1), "b": ("t.c", 3), "c": ("o.y", 100)}
    assert cpputil.tokens(output.encode()) == cpputil.tokens(b'a 1 "t.c" h 1 "x.h" b 3 "t.c" c 100 "o.y"')


def test_blank_lines_keep_the_numbers(cpp, tmp_path):
    """up to nine skipped lines stay empty lines, more become a new marker"""
    for skipped in (1, 8, 9, 10, 40):
        status, output = cpputil.run(cpp, tmp_path, {"t.c": "a\n#if 0\n" + "x\n" * skipped + "#endif\nb\n"})
        assert status == 0 and places(output)["b"] == ("t.c", skipped + 4), (skipped, output)


def test_c0_reads_the_markers(c1tools, tmp_path):
    (tmp_path / "y.c").write_text('#line 100 "g.y"\nint j = nothing;\n')
    with pytest.raises(cpputil.tc.ToolError, match=r"g\.y:100:"):
        cpputil.tc.compile(str(tmp_path / "y.c"), str(tmp_path), c1tools)
    (tmp_path / "x.h").write_text("\n\nint i = nothing;\n")
    (tmp_path / "t.c").write_text('#define A 1\n#if 0\n' + "\n" * 20 + '#endif\n#include "x.h"\n')
    with pytest.raises(cpputil.tc.ToolError, match=r"x\.h:3:"):
        cpputil.tc.compile(str(tmp_path / "t.c"), str(tmp_path), c1tools)


def test_comments_and_continuation_lines(cpp, tmp_path):
    text = ("#define A /* one\ntwo */ 1 // three\n#define B a \\\n b\nA/**/B lo\\\nng /* x\ny */\n__LINE__\n"
            "#de\\\nfine C 3\nC ??= ??( __LINE__\n")
    assert cpputil.out(cpp, tmp_path, text) == "1 a b long 8 3 # [ 11"


UNIT = ('#define JOIN_THE_ARGUMENTS(first, second) first ## second\n'
        'JOIN_THE_ARGUMENTS(a_rather_long_iden\\\ntifier, _tail) /* a comment ** / across */ "a string /* no comment */" '
        "'c' JOIN_THE_ARGUMENTS(\n x ,\n y ) 1.5e+3 >>= // end\nvery_long_identifier_" + "q" * 40 + " ??= %d\n")


def test_buffer_borders(cpp, tmp_path):
    """the input is read in pieces of 1014 bytes, the output buffer has 256: every construct at every border"""
    bad = []
    for start in range(1014 - len(UNIT) - 2, 1016, 3):
        text = ";" * start + "\n" + UNIT % start + ";" * 700 + "\n" + UNIT % start
        got = cpputil.out(cpp, tmp_path, text)
        one = ('a_rather_long_identifier_tail "a string /* no comment */" \'c\' xy 1.5e+3 >>= very_long_identifier_'
               + "q" * 40 + " # %d" % start)
        if got.replace("; ", "").strip("; ") != "%s %s" % (one, one) and got.split(";")[-1].strip() != one:
            bad.append((start, got[-300:]))
        elif got.count(one) != 2:
            bad.append((start, got[-300:]))
    assert bad == []


def test_very_long_lines_and_macros(cpp, tmp_path):
    body = " + ".join("v%d" % i for i in range(300))
    text = "#define LONG %s\nLONG\n#define f(x) x x\nf(f(LONG))\n" % body
    assert cpputil.out(cpp, tmp_path, text) == " ".join([body] * 5)


def test_expansion_beyond_the_memory_ends_with_a_message(cpp, tmp_path):
    """an argument of 15000 characters does not fit beside its copies into 64 KB"""
    body = " + ".join("v%d" % i for i in range(2000))
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "#define LONG %s\n#define f(x) x x\nf(LONG)\n" % body})
    assert status == 1 and "out of mem" in output


def test_more_macro_text_than_the_memory_pages(cpp, tmp_path):
    """600 macros of 80 characters: the virtual memory of cpp writes its pages to /tmp and reads them again"""
    words = ["w%d_%s" % (i, "z" * 55) for i in range(600)]
    text = "".join("#define m%d %s\n" % (i, w) for i, w in enumerate(words))
    text += "".join("m%d\n" % i for i in range(0, 600, 7)) + "m0 m599\n"
    want = words[::7] + [words[0], words[599]]
    assert cpputil.out(cpp, tmp_path, text).split() == [w[:] for w in want]


# ---- options

def test_predefined_names(cpp, tmp_path):
    names = "unix z8001 __z8001__ BSD2_11 __BSD2_11__ __STDC__ __STDC_VERSION__ pdp11 __pdp11__"
    assert cpputil.out(cpp, tmp_path, names + "\n") == "1 1 1 1 1 1 199901L pdp11 __pdp11__"
    assert cpputil.out(cpp, tmp_path, names + "\n", "-t") == "1 1 1 1 1 __STDC__ __STDC_VERSION__ pdp11 __pdp11__"


def test_define_undefine_include(cpp, tmp_path):
    text = "x V W U\n"
    got = cpputil.out(cpp, tmp_path, text, "-DV", "-DW=a+b", "-DU=1", "-UU", "-if.h", **{"f.h": "first\n"})
    assert got == "first x 1 a + b U"


def test_include_on_the_command_line(cpp, tmp_path):
    """-i includes from the command line, which has no page of the virtual memory (upstream cpp would not end here)"""
    files = {"f.h": "first\n", "g.h": "#define G second\n#include \"f.h\"\n"}
    assert cpputil.out(cpp, tmp_path, "G\n", "-if.h", "-ig.h", "-DA", **files) == "first first second"


def test_no_markers_comments_and_output_file(cpp, tmp_path):
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "a /* c */ // d\nb\n"}, ["-P", "t.c"])
    assert status == 0 and "#" not in output and "c" not in output.split()
    status, output = cpputil.run(cpp, tmp_path, {}, ["-C", "-P", "t.c", "o.i"])
    assert status == 0 and output == "" and "a /* c */ // d" in (tmp_path / "o.i").read_text()
    # an existing, longer output file is cut
    (tmp_path / "o.i").write_text("x" * 5000)
    assert cpputil.run(cpp, tmp_path, {}, ["-P", "t.c", "o.i"])[0] == 0
    assert (tmp_path / "o.i").read_text().split() == ["a", "b"]


def test_warnings_as_errors_and_version(cpp, tmp_path):
    files = {"t.c": "#warning w\nx\n"}
    status, output = cpputil.run(cpp, tmp_path, files, ["t.c"])
    assert status == 0 and "t.c:1: warning: #warning w" in output
    assert cpputil.run(cpp, tmp_path, files, ["-E", "t.c"])[0] == 2
    assert cpputil.run(cpp, tmp_path, {"t.c": "x\n"}, ["-E", "t.c"])[0] == 0
    assert "PCC preprocessor version" in cpputil.run(cpp, tmp_path, files, ["-v", "t.c"])[1]


def test_dependencies(cpp, tmp_path):
    files = {"t.c": '#include "x.h"\n', "x.h": "h\n"}
    status, output = cpputil.run(cpp, tmp_path, files, ["-M", "t.c"])
    assert status == 0 and output.splitlines() == ["t.o: t.c", "t.o: x.h", "t.o: t.c"]
    assert "x.h:" in cpputil.run(cpp, tmp_path, files, ["-M", "-xMP", "t.c"])[1].splitlines()
    assert cpputil.run(cpp, tmp_path, files, ["-M", "-xMT,a.b", "t.c"])[1].startswith("a.o:")


def test_list_of_definitions_assembler_and_system_headers(cpp, tmp_path):
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "x\n"}, ["-dM", "-DQ", "t.c"])
    assert status == 0 and "#define Q 1" in output.splitlines() and "#define z8001 1" in output.splitlines()
    assert cpputil.out(cpp, tmp_path, "# a comment of as\nx\n", "-A") == "x"
    os.makedirs(tmp_path / "d", exist_ok=True)
    (tmp_path / "d" / "s.h").write_text("s\n")
    status, output = cpputil.run(cpp, tmp_path, {"t.c": "#include <s.h>\n"}, ["-Sd", "t.c"])
    assert status == 0 and '# 1 "d/s.h" 3' in output


# ---- wrong input

@pytest.mark.parametrize("text, message", [
    ("#if 1\nx\n", "unterminated conditional"),
    ("#ifdef A\n", "unterminated conditional"),
    ("/* never\n", "comment at line 1 never ends"),
    ("#endif\n", "#endif in non-conditional section"),
    ("#else\n", "#else in non-conditional section"),
    ("#if 1\n#else\n#else\n#endif\n", "too many #else"),
    ("#define f(a, b) a\nf(1)\n", "wrong arg count"),
    ("#define f(a, b) a\nf(1, 2, 3)\n", "wrong arg count"),
    ("#define f(a) a\nf(1\n", "eof in macro"),
    ("#define f(a, a) a\n", "Duplicate parameter"),
    ("#define 1\n", "bad #define"),
    ("#include <nothing.h>\n", "cannot find 'nothing.h'"),
    ("#include nothing\n", "bad #include"),
    ("#if 1/0\n#endif\n", "division by zero"),
    ("#if 1 +\n#endif\n", "bad terminal"),
    ("#if 3000000000 > 0\n#endif\n", "constant is out of range"),
    ("#error stop here\n", "#error stop here"),
    ("#line x\n", "bad #line"),
])
def test_errors(cpp, tmp_path, text, message):
    status, output = cpputil.run(cpp, tmp_path, {"t.c": text})
    assert status == 1 and message in output and "t.c:" in output, output


def test_unterminated_string_is_a_warning(cpp, tmp_path):
    status, output = cpputil.run(cpp, tmp_path, {"t.c": 'a "bc\nd\n'})
    assert status == 0 and "t.c:1: warning: unterminated literal" in output


def test_missing_file_and_wrong_option(cpp, tmp_path):
    status, output = cpputil.run(cpp, tmp_path, {}, ["no.c"])
    assert status == 1 and "error open no.c" in output
    status, output = cpputil.run(cpp, tmp_path, {"t.c": ""}, ["-Z", "t.c"])
    assert status == 1 and "Usage: cpp" in output
