"""ar, ranlib, nm, size, strip and nlist() of 2.11BSD for the Z8001 (plan M1.1), run under m8krun and checked against
tools/aout.py."""
import os
import time

import pytest

import aout
import tc
from objutil import A, B, D, T, U, X, archive, define, guest, obj, ref, sym

pytestmark = pytest.mark.system
LONG = "a_member_name_of_more_than_15.o"             # 31 characters, odd
FILES = {"a.o": define("_a"), "bb.o": define("_bb", kind=D, words=2), LONG: ref("_bb")}
ODD = "another_name_19_c.o"                          # 19 characters


class Dir:
    def __init__(self, tools, path):
        self.tools, self.path = tools, str(path)

    def run(self, program, *args, files=None):
        return guest(self.tools[program], self.path, *args, files=files)

    def ok(self, program, *args, files=None):
        r = self.run(program, *args, files=files)
        assert r.status == 0, (program, args, r.status, r.output)
        return r.output

    def read(self, name):
        with open(os.path.join(self.path, name), "rb") as f:
            return f.read()

    def write(self, name, data, mtime=None):
        with open(os.path.join(self.path, name), "wb") as f:
            f.write(data)
        if mtime:
            os.utime(os.path.join(self.path, name), (mtime, mtime))

    def members(self, name="l.a"):
        data = self.read(name)
        assert aout.check_data(data) == [] or any(m.name == aout.SYMDEF for m in aout.read_archive(data))
        return aout.read_archive(data)

    def names(self, name="l.a"):
        return [m.name for m in self.members(name)]


@pytest.fixture
def d(objtools, tmp_path):
    directory = Dir(objtools, tmp_path)
    for name, data in dict(FILES, **{ODD: define("_odd")}).items():
        directory.write(name, data)
    return directory


ALL = ["a.o", "bb.o", LONG]


# ---- ar

def test_ar_r_creates_and_our_archive_is_read_by_python(d):
    out = d.ok("ar", "r", "l.a", *ALL)
    assert out == "ar: creating archive l.a.\n"
    members = d.members()
    assert [(m.name, m.data) for m in members] == [(n, FILES[n]) for n in ALL]
    assert aout.check_data(d.read("l.a")) == []
    st = os.stat(os.path.join(d.path, "a.o"))
    assert members[0].date == int(st.st_mtime) and members[0].mode & 0o777 == st.st_mode & 0o777
    assert d.ok("ar", "cr", "m.a", "a.o") == ""                                     # c: no message


def test_ar_reads_an_archive_of_python(d):
    d.write("l.a", aout.write_archive([aout.Member(n, FILES[n], 3600, 0, 1, 0o100640) for n in ALL]))
    assert d.ok("ar", "t", "l.a").split("\n")[:-1] == ALL
    assert d.ok("ar", "t", "l.a", "bb.o", LONG).split() == ["bb.o", LONG]
    lines = d.ok("ar", "tv", "l.a").splitlines()
    assert lines[0].split()[:3] == ["rw-r-----", "0/1", str(len(FILES["a.o"]))] and lines[2].endswith(" " + LONG)
    assert "1970" in lines[0]
    r = d.run("ar", "t", "l.a", "no.o")
    assert r.status == 1 and "no.o: not found in archive" in r.output


def test_ar_p(d):
    d.write("l.a", aout.write_archive([aout.Member("t1", b"one\n"), aout.Member(LONG, b"two!\n"),
                                       aout.Member("t3", b"three\n")]))
    assert d.ok("ar", "p", "l.a") == "one\ntwo!\nthree\n"
    assert d.ok("ar", "p", "l.a", LONG, "t3") == "two!\nthree\n"
    assert d.ok("ar", "pv", "l.a", "t3") == "\n<t3>\n\nthree\n"


def test_ar_x(d):
    contents = {"t1": b"odd", LONG: b"two!\n", ODD: b"x", "t4": b"last"}
    d.write("l.a", aout.write_archive([aout.Member(n, c, 3600, 0, 0, 0o100600) for n, c in contents.items()]))
    for n in contents:
        if os.path.exists(os.path.join(d.path, n)):
            os.unlink(os.path.join(d.path, n))
    assert d.ok("ar", "xv", "l.a").split("\n")[:-1] == ["x - " + n for n in contents]
    for n, c in contents.items():
        f = n[:14]                  # names of files under m8krun (V7); the member keeps its full name
        assert d.read(f) == c and os.stat(os.path.join(d.path, f)).st_mode & 0o777 == 0o600
        assert os.stat(os.path.join(d.path, f)).st_mtime > 10 ** 9
    d.ok("ar", "xo", "l.a", "t1")
    assert int(os.stat(os.path.join(d.path, "t1")).st_mtime) == 3600
    d.write("t4", b"newer")
    d.ok("ar", "xu", "l.a", "t4")
    assert d.read("t4") == b"newer"                                                 # u: the file is younger
    d.ok("ar", "x", "l.a", "t4")
    assert d.read("t4") == b"last"


def test_ar_d(d):
    d.ok("ar", "cr", "l.a", LONG, ODD, "a.o", "bb.o")
    assert d.ok("ar", "dv", "l.a", ODD, "a.o") == "d - %s\nd - a.o\n" % ODD
    assert d.names() == [LONG, "bb.o"] and d.members()[1].data == FILES["bb.o"]
    size = os.path.getsize(os.path.join(d.path, "l.a"))
    assert size == len(aout.write_archive(d.members()))                             # the file is cut
    r = d.run("ar", "d", "l.a", "no.o")
    assert r.status == 1 and "not found" in r.output


@pytest.mark.parametrize("args, order", [(["m", "l.a", LONG], ["a.o", "bb.o", ODD, LONG]),
                                         (["ma", "a.o", "l.a", ODD], ["a.o", ODD, LONG, "bb.o"]),
                                         (["mb", "a.o", "l.a", "bb.o"], ["bb.o", "a.o", LONG, ODD]),
                                         (["mi", LONG, "l.a", ODD], ["a.o", ODD, LONG, "bb.o"])],
                         ids=["end", "after", "before", "insert"])
def test_ar_m(d, args, order):
    d.ok("ar", "cr", "l.a", "a.o", LONG, "bb.o", ODD)
    d.ok("ar", *args)
    assert d.names() == order and aout.check_data(d.read("l.a")) == []


@pytest.mark.parametrize("args, order", [(["r", "l.a", ODD], ["a.o", LONG, "bb.o", ODD]),
                                         (["ra", "a.o", "l.a", ODD], ["a.o", ODD, LONG, "bb.o"]),
                                         (["rb", "bb.o", "l.a", ODD], ["a.o", LONG, ODD, "bb.o"]),
                                         (["ri", "a.o", "l.a", ODD], [ODD, "a.o", LONG, "bb.o"])],
                         ids=["end", "after", "before", "insert"])
def test_ar_r_positions(d, args, order):
    d.ok("ar", "cr", "l.a", "a.o", LONG, "bb.o")
    d.ok("ar", *args)
    assert d.names() == order and aout.check_data(d.read("l.a")) == []


def test_ar_r_replaces_and_u_only_younger_files(d):
    d.ok("ar", "cr", "l.a", *ALL)
    new = define("_a", words=5)
    d.write("a.o", new, mtime=1000)
    assert d.ok("ar", "ruv", "l.a", "a.o") == "" and d.members()[0].data == FILES["a.o"]
    assert d.ok("ar", "rv", "l.a", "a.o", ODD) == "r - a.o\na - %s\n" % ODD
    assert d.members()[0].data == new and d.names() == ALL + [ODD]
    d.write("bb.o", new, mtime=time.time() + 100)
    d.ok("ar", "ru", "l.a", "bb.o")
    assert d.members()[1].data == new


def test_ar_q(d):
    d.ok("ar", "qc", "l.a", "a.o")
    assert d.ok("ar", "qv", "l.a", ODD, "a.o") == "q - %s\nq - a.o\n" % ODD
    assert d.names() == ["a.o", ODD, "a.o"] and aout.check_data(d.read("l.a")) == []


def test_ar_T_cuts_names(d):
    r = d.run("ar", "crT", "l.a", LONG)
    assert r.status == 0 and "truncated to %s" % LONG[:15] in r.output
    assert d.names() == [LONG[:15]]
    assert d.ok("ar", "tT", "l.a", LONG) == LONG + "\n"


def test_ar_errors(d):
    d.write("junk", b"not an archive")
    for args, message in ((["t", "junk"], "Invalid argument"), (["t", "no.a"], "No such file"),
                          (["dr", "l.a", "a.o"], "illegal option combination"), (["z", "l.a"], "usage"),
                          (["v", "l.a"], "one of options"), (["ma", "no", "l.a", "a.o"], "No such file")):
        r = d.run("ar", *args)
        assert r.status == 1 and message in r.output, (args, r.output)
    d.ok("ar", "cr", "l.a", "a.o")
    r = d.run("ar", "ma", "no.o", "l.a", "a.o")
    assert r.status == 1 and "archive member not found" in r.output


# ---- ranlib

def toc_of(data):
    members = aout.read_archive(data)
    return members[0], aout.read_toc(members[0].data)


def test_ranlib_writes_the_table_of_python(d):
    common = obj(symbols=[sym("_common_of_32_characters_abcdefg", X | U, 4), sym("_undefined", X | U), sym("l", T)])
    d.write("c.o", common)
    d.ok("ar", "cr", "l.a", LONG, "a.o", ODD, "bb.o", "c.o")
    d.ok("ranlib", "l.a")
    data = d.read("l.a")
    assert aout.check_data(data) == []
    head, entries = toc_of(data)
    plain = [m for m in aout.read_archive(data)[1:]]
    want_head, want = toc_of(aout.write_archive(plain, ranlib=True))
    assert head.name == "__.SYMDEF" and entries == want and head.data == want_head.data
    assert [n for n, _ in entries] == ["_a", "_odd", "_bb", "_common_of_32_characters_abcdefg"]
    assert abs(head.date - time.time() - 3) < 30
    d.ok("ranlib", "l.a")                                   # again: the old table is replaced
    assert d.read("l.a")[8 + 60:] == data[8 + 60:]


def test_ranlib_t_and_errors(d):
    d.ok("ar", "cr", "l.a", "a.o")
    r = d.run("ranlib", "-t", "l.a")
    assert r.status == 1 and "no symbol table" in r.output
    old = archive([("a.o", FILES["a.o"])], date=5)
    d.write("l.a", old)
    d.ok("ranlib", "-t", "l.a")
    new = d.read("l.a")
    assert abs(toc_of(new)[0].date - time.time() - 3) < 30 and new[8 + 28:] == old[8 + 28:]
    assert d.run("ranlib").status == 1 and d.run("ranlib", "no.a").status == 1


# ---- nm

NAMES = obj(text=[0, 0], data=[0], bss=2, symbols=[
    sym("_main", X | T, 2), sym("_a_long_name_with_32_characters_", X | D, 4), sym("_b", X | B, 6),
    sym("_abs", X | A, 0o17), sym("_und", X | U), sym("_com", X | U, 8), sym("local", T, 0), sym("x.o", aout.N_FN, 0),
    sym("reg", aout.N_REG, 5), sym("", T, 9), aout.Symbol("_over", X | T, 1, 3)])
LINES = [("000002", "T", "_main"), ("000004", "D", "_a_long_name_with_32_characters_"), ("000006", "B", "_b"),
         ("000017", "A", "_abs"), (None, "U", "_und"), ("000010", "C", "_com"), ("000000", "t", "local"),
         ("000000", "f", "x.o"), ("000005", "r", "reg"), ("000001", "T", "_over 3")]


def nm_text(lines):
    return "".join("%s %s %s\n" % (v or "      ", c, n) for v, c, n in lines)


def by_name(line):
    return line[2].split()[0]


def by_value(line):
    return (int(line[0] or "0", 8), by_name(line))


@pytest.mark.parametrize("flags, expected", [
    ([], sorted(LINES, key=by_name)),
    (["-p"], LINES),
    (["-n"], sorted(LINES, key=by_value)),
    (["-r"], sorted(LINES, key=by_name, reverse=True)),
    (["-nr"], sorted(LINES, key=by_value, reverse=True)),
    (["-g"], sorted([l for l in LINES if l[1].isupper()], key=by_name)),
], ids=["name", "file order", "value", "reverse", "value reverse", "global"])
def test_nm(d, flags, expected):
    d.write("x.o", NAMES)
    assert d.ok("nm", *flags, "x.o") == nm_text(expected)


def test_nm_u_o_and_several_files(d):
    d.write("x.o", NAMES)
    assert d.ok("nm", "-u", "x.o") == "_und\n"
    assert d.ok("nm", "-o", "x.o", "a.o") == "".join("x.o:%s %s %s\n" % (v or "      ", c, n)
                                                   for v, c, n in sorted(LINES, key=by_name)) + "a.o:000000 T _a\n"
    assert d.ok("nm", "x.o", "a.o").endswith("\na.o:\n000000 T _a\n")
    assert d.ok("nm", "a.o") == "000000 T _a\n"


def test_nm_of_an_archive_with_long_names(d):
    d.write("l.a", archive([(ODD, define("_odd")), (LONG, define("_long")), ("a.o", define("_a"))]))
    assert d.ok("nm", "l.a") == "".join("\n%s:\n000000 T %s\n" % p for p in ((ODD, "_odd"), (LONG, "_long"), ("a.o", "_a")))
    assert d.ok("nm", "-o", "l.a").splitlines()[1] == "l.a:%s:000000 T _long" % LONG


def test_nm_default_file_and_errors(d):
    d.write("a.out", define("_a"))
    assert d.ok("nm") == "000000 T _a\n"
    d.write("junk", b"x" * 40)
    d.write("s", aout.write(aout.Object(text=b"\0\0", flag=1)))
    for args, status, message in ((["junk"], 1, "bad format"), (["no"], 1, "cannot open"), (["s"], 1, "no name list"),
                                  (["-z", "s"], 2, "invalid argument")):
        r = d.run("nm", *args)
        assert r.status == status and message in r.output, (args, r.output)


# ---- size

def test_size(d):
    d.write("p", aout.write(aout.Object(text=bytes(40000), data=bytes(30000), bss=50000, flag=1)))
    d.write("o", aout.write(aout.Object(magic=aout.A_MAGIC6, text=bytes(8), flag=1, max_ovl=6,
                                        overlays=[bytes(4), b"", bytes(6)] + [b""] * 12)))
    head = "text\tdata\tbss\tdec\thex\n"
    # %lx of the seed libc prints capital digits
    d.ok = lambda *a, ok=d.ok: ok(*a).lower()
    head = head.lower()
    assert d.ok("size", "p") == head + "40000\t30000\t50000\t120000\t1d4c0\n"
    assert d.ok("size", "a.o", "p") == head + "2\t0\t0\t2\t2\ta.o\n40000\t30000\t50000\t120000\t1d4c0\tp\n"
    assert d.ok("size", "o") == head + "8\t0\t0\t8\t8\ttotal text: 18\n\toverlays: 4,0,6\n"
    d.write("junk", b"x" * 40)
    r = d.run("size", "junk", "no", "a.o")
    assert r.status == 2 and "junk not an object file" in r.output and "no: " in r.output and "a.o" in r.output


# ---- strip

def test_strip(d):
    linked = aout.write(aout.Object(text=aout.pack_words([1, 2]), data=aout.pack_words([3]), bss=4, flag=1,
                                    symbols=[sym("_main", X | T)]))
    d.write("p", linked)
    d.write("q", FILES["bb.o"])
    d.write("junk", b"x" * 40)
    r = d.run("strip", "junk", "no", "p", "q")
    assert r.status == 1 and "junk not in a.out format" in r.output and "strip: no:" in r.output
    want = aout.write(aout.Object(text=aout.pack_words([1, 2]), data=aout.pack_words([3]), bss=4, flag=1))
    assert d.read("p") == want
    o = aout.read(d.read("q"))
    assert (o.flag, o.symbols, o.trel, aout.words(o.data)) == (1, [], None, [0x2222] * 2)
    assert len(d.read("q")) == 16 + 4 and d.read("junk") == b"x" * 40
    d.ok("strip", "p")
    assert d.read("p") == want


def test_strip_keeps_the_overlays(d):
    o = aout.Object(magic=aout.A_MAGIC6, text=b"\1\1", data=b"\4\4", flag=1, max_ovl=4,
                    overlays=[b"\2\2\2\2", b"\3\3"] + [b""] * 13, symbols=[sym("_f", X | T)])
    d.write("o", aout.write(o))
    d.ok("strip", "o")
    o.symbols, o.strtab = [], False
    assert d.read("o") == aout.write(o)


def test_stripped_program_runs(d, c1tools, newld):
    d.write("m.c", b'main(){ printf("hi %d\\n", 6 * 7); return 0; }\n')
    r = tc.compile(os.path.join(d.path, "m.c"), d.path, c1tools)
    prog = os.path.join(d.path, "m")
    tc.link([r.path], prog, c1tools.replace(newld=newld), separate=True)
    before = os.path.getsize(prog)
    d.ok("strip", "m")
    assert os.path.getsize(prog) < before and aout.read(d.read("m")).symbols == []
    assert tc.run_guest(prog, [], d.path) == (0, "hi 42\n")


# ---- nlist()

NLIST_C = """#include <nlist.h>
#include <stdio.h>
struct nlist list[] = {
	{ "_a_name_that_differs_at_the_end_1" }, { "_a_name_that_differs_at_the_end_2" }, { "_short" },
	{ "_missing_name_in_the_program" }, { 0 } };
main(argc, argv)
char **argv;
{
	register struct nlist *p;

	printf("%d\\n", nlist(argv[1], list));
	for (p = list; p->n_name; p++)
		printf("%s %d %u %d\\n", p->n_name, p->n_type, p->n_value, p->n_ovly);
	return 0;
}
"""


@pytest.fixture(scope="module")
def nlist_program(c1tools, newld, tmp_path_factory):
    build = tmp_path_factory.mktemp("nlist")
    tools = c1tools.replace(newld=newld)
    (build / "n.c").write_text(NLIST_C)
    options = tc.tool_options("nlist", tools)
    r = tc.compile(str(build / "n.c"), str(build), tools, **options)
    tc.link([r.path] + tc.build_nlist(tools, str(build)), str(build / "n"), tools, separate=True)
    return str(build / "n")


def test_nlist_finds_long_names(nlist_program, tmp_path):
    one, two = ("_a_name_that_differs_at_the_end_" + c for c in "12")
    symbols = [sym("x%d" % k, T, k) for k in range(100)] + [sym(one, X | T, 100), aout.Symbol(two, X | D, 60000, 2),
                                                          sym("_short", X | B, 4), sym("_shorter", X | B, 8)]
    for magic, extra in ((aout.A_MAGIC1, {}), (aout.A_MAGIC6, dict(overlays=[bytes(4)] + [b""] * 14, max_ovl=4))):
        (tmp_path / "p").write_bytes(aout.write(aout.Object(magic=magic, text=bytes(6), flag=1, symbols=symbols, **extra)))
        r = guest(nlist_program, str(tmp_path), "p")
        assert r.output.split("\n")[:-1] == [
            "1", "%s 34 100 0" % one, "%s 35 60000 2" % two, "_short 36 4 0", "_missing_name_in_the_program 0 0 0"]
    r = guest(nlist_program, str(tmp_path), "no")
    assert r.output.startswith("-1\n")


# ---- counter-checks: without the corrections of the originals the tests above fail

WITHOUT = {
    "nm, long names": ("nm", "nm.c", [("off += chdr.lname;", ";")], test_nm_of_an_archive_with_long_names),
    "ar, pad byte": ("ar", "archive.c", [("(size == chdr.size ? size + chdr.lname : size) & 1", "size & 1")], test_ar_d),
    "ar, xu": ("ar", "extract.c", [("next header */\n\t\t\tskip_arobj(afd);", "*/")], None),
    "ranlib, pad byte": ("ranlib", "archive.c", [("(size == chdr.size ? size + chdr.lname : size) & 1", "size & 1")],
                         test_ranlib_writes_the_table_of_python),
}


def extract_younger(d):
    """a member that u leaves alone, then one that is extracted"""
    d.write("l.a", aout.write_archive([aout.Member("t1", b"old", 3600, 0, 0, 0o100600), aout.Member("t2", b"new", 3600, 0, 0, 0o100600)]))
    d.write("t1", b"younger")
    d.ok("ar", "xu", "l.a")
    assert d.read("t1") == b"younger" and d.read("t2") == b"new"


def test_ar_xu_goes_on_behind_a_younger_file(d):
    extract_younger(d)


@pytest.mark.parametrize("name", WITHOUT)
def test_without_the_correction_the_test_fails(d, c1tools, tmp_path, name):
    program, module, edits, check = WITHOUT[name]
    build = tmp_path / "build"
    d.tools = dict(d.tools, **{program: tc.build_tool(program, c1tools, str(build), edits={module: edits})})
    with pytest.raises((AssertionError, OSError, aout.FormatError)):
        (check or extract_younger)(d)
