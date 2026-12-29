"""ld of 2.11BSD for the Z8001 on synthetic objects (plan M1.1): resolution, relocation, archives, options, messages
and limits."""
import concurrent.futures
import os
import random

import pytest

import aout
import ldmodel
import tc
from objutil import A, B, D, T, U, X, archive, define, guest, obj, ref, sym, symbols

pytestmark = pytest.mark.system
EXT0 = aout.reloc(aout.R_EXT, 0)


@pytest.fixture
def ld(newld, tmp_path):
    count = [0]

    def run(*args, files=None, directory=None, timeout=60):
        """run ld in a directory of its own (or `directory`)"""
        count[0] += 1
        return guest(newld, directory or str(tmp_path / str(count[0])), *args, files=files,
                     timeout=timeout)

    run.tmp = tmp_path
    return run


def words(o):
    return aout.words(o.text), aout.words(o.data)


def ok(r):
    assert r.status == 0 and "ndefined" not in r.output, (r.status, r.output)
    o = r.obj()
    assert aout.check(os.path.join(r.directory, "a.out")) == []
    return o


# ---- resolution and relocation

def test_every_kind_of_symbol(ld):
    files = {
        "u.o": obj(text=[0, 0, 0, 0, 0], data=[0, 4], bss=2,
                   symbols=[sym("_t", X | U), sym("_d", X | U), sym("_b", X | U), sym("_a", X | U), sym("_c", X | U, 3)],
                   trel=[aout.reloc(aout.R_EXT, k) for k in range(5)], drel=[0, aout.reloc(aout.R_EXT, 2)]),
        "v.o": obj(text=[1, 2], data=[3], bss=4, symbols=[sym("_t", X | T, 2), sym("_d", X | D, 4), sym("_b", X | B, 8),
                                                         sym("_a", X | A, 0x1234), sym("_c", X | U, 9)])}
    o = ok(ld("u.o", "v.o", files=files))
    # text 10 + 4, data 4 + 2, then the common of 9 bytes rounded to 10, then bss 2 + 4
    assert (o.magic, len(o.text), len(o.data), o.bss, o.flag) == (aout.A_MAGIC1, 14, 6, 16, 1)
    got = symbols(o)
    assert got == {"_t": (X | T, 12), "_d": (X | D, 14 + 4 + 0), "_b": (X | B, 20 + 10 + 2 + 2), "_a": (X | A, 0x1234),
                   "_c": (X | B, 20)}
    assert words(o) == ([12, 18, 34, 0x1234, 20, 1, 2], [0, 4 + 34, 3])


@pytest.mark.parametrize("sizes", [(2, 8, 4), (8, 2, 4), (4, 4, 8)])
def test_largest_common_size_wins(ld, sizes):
    files = {"%d.o" % k: obj(symbols=[sym("_c", X | U, n)]) for k, n in enumerate(sizes)}
    assert ok(ld(*sorted(files), files=files)).bss == 8


def test_a_definition_replaces_a_common(ld):
    o = ok(ld("c.o", "d.o", files={"c.o": obj(symbols=[sym("_v", X | U, 100)]), "d.o": define("_v", kind=D)}))
    assert (o.bss, symbols(o)["_v"]) == (0, (X | D, 0))


def test_names_of_the_loader(ld):
    files = {"a.o": obj(text=[0, 0, 0], data=[0], bss=6,
                        symbols=[sym("_etext", X | U), sym("_edata", X | U), sym("_end", X | U)],
                        trel=[aout.reloc(aout.R_EXT, k) for k in range(3)])}
    assert words(ok(ld("a.o", files=files)))[0] == [6, 8, 14]
    assert words(ok(ld("-i", "a.o", files=files)))[0] == [6, 2, 8]
    r = ld("b.o", files={"b.o": define("_etext")})
    assert r.status == 2 and "attempt to redefine loader-defined symbol" in r.output and not r.executable()


def test_pc_relative(ld):
    """the stored value is target minus place; after linking it still is"""
    a = obj(text=[0, 0], symbols=[sym("_f", X | U)], trel=[aout.reloc(aout.R_EXT, 0, True), 0])
    b = obj(text=[7, 7], symbols=[sym("_f", X | T, 2)])
    pad = obj(text=[5] * 10, symbols=[sym("p", T)])
    o = ok(ld("p.o", "a.o", "b.o", files={"a.o": a, "b.o": b, "p.o": pad}))
    # the word of a.o stands at 20, its file at 20 too: _f = 24 + 2, minus the start of the text of a.o
    assert aout.words(o.text)[10] == 26 - 20
    local = obj(text=[4, 0, 0], symbols=[sym("s", T)], trel=[aout.reloc(aout.R_TEXT, 0, True), 0, 0])
    o = ok(ld("p.o", "l.o", files={"p.o": pad, "l.o": local}))
    assert aout.words(o.text)[10] == 4


@pytest.mark.parametrize("mode, flags", [("normal", []), ("i", ["-i"]), ("n", ["-n"])])
def test_against_the_model(newld, tmp_path, mode, flags):
    rnd = random.Random(8001 + len(flags) + ord(mode[0]))
    cases = [ldmodel.random_program(rnd) for _ in range(40)]

    def one(k):
        files = {"%d.o" % i: f for i, f in enumerate(cases[k])}
        r = guest(newld, str(tmp_path / str(k)), *flags, *sorted(files), files=files)
        magic, text, data, bss, values = ldmodel.link([files[n] for n in sorted(files)], mode)
        assert r.status == 0, (k, r.output)
        o = r.obj()
        assert (o.magic, aout.words(o.text), aout.words(o.data), o.bss) == (magic, text, data, bss), k
        assert {n: v for n, (_, v) in symbols(o).items()} == values, k

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        list(pool.map(one, range(len(cases))))


# ---- -r

def parts():
    return {
        "a.o": obj(text=[0, 0, 2], data=[0, 6], bss=2,
                   symbols=[sym("L1", T, 2), sym("_g", X | U), sym("_c", X | U, 6), sym("_h", X | U),
                            sym("_main", X | T, 0)],
                   trel=[aout.reloc(aout.R_EXT, 1), aout.reloc(aout.R_EXT, 2, True), aout.reloc(aout.R_TEXT)],
                   drel=[aout.reloc(aout.R_EXT, 3), aout.reloc(aout.R_DATA)]),
        "b.o": obj(text=[0, 8], data=[0], bss=4,
                   symbols=[sym("_g", X | T, 2), sym("_c", X | U, 10), sym("_h", X | U)],
                   trel=[aout.reloc(aout.R_EXT, 2), aout.reloc(aout.R_BSS)], drel=[aout.reloc(aout.R_EXT, 1)]),
        "c.o": obj(text=[0], data=[2], symbols=[sym("_h", X | D, 2), sym("_main", X | U)], trel=[aout.reloc(aout.R_EXT, 1)])}


def same_program(a, b):
    assert (a.text, a.data, a.bss, a.magic, a.flag) == (b.text, b.data, b.bss, b.magic, b.flag)
    assert symbols(a) == symbols(b)


def test_two_steps_with_r_give_the_same_program(ld):
    d = str(ld.tmp / "r")
    once = ok(ld("a.o", "b.o", "c.o", files=parts(), directory=str(ld.tmp / "once")))
    r = ld("-r", "-o", "ab.o", "a.o", "b.o", files=parts(), directory=d)
    assert r.status == 0, r.output
    partial = r.obj("ab.o")
    assert partial.flag == 0 and aout.check(os.path.join(d, "ab.o")) == []
    assert symbols(partial)["_c"] == (X | U, 10) and symbols(partial)["_h"] == (X | U, 0)    # not yet defined
    same_program(once, ok(ld("ab.o", "c.o", directory=d)))
    r = ld("-r", "-o", "abc.o", "ab.o", "c.o", directory=d)                                  # -r of an -r file
    assert r.status == 0, r.output
    same_program(once, ok(ld("abc.o", directory=d)))


def test_d_defines_the_commons_of_r(ld):
    r = ld("-r", "-d", "a.o", "b.o", "c.o", files=parts())
    assert r.status == 0 and symbols(r.obj())["_c"][0] == X | B and r.obj().flag == 0, r.output


def test_relocation_word_cannot_name_symbol_4096(ld):
    many = obj(text=[0], symbols=[sym("_u", X | U)] + [sym("l%d" % k, T) for k in range(4100)], trel=[EXT0])
    r = ld("-r", "m.o", files={"m.o": many})
    assert r.status != 0 and "too many symbols for a relocation word" in r.output
    assert ld("-r", "-x", "m.o", files={"m.o": many}).status == 0          # without the locals it fits


# ---- archives

def lib(order, **kw):
    """f calls g, g calls h; a member nobody needs"""
    members = {"f": ("f.o", obj(text=[1, 0], symbols=[sym("_g", X | U), sym("_f", X | T)], trel=[0, EXT0])),
               "g": ("g.o", obj(text=[2, 0], symbols=[sym("_h", X | U), sym("_g", X | T)], trel=[0, EXT0])),
               "h": ("h.o", obj(text=[3], symbols=[sym("_h", X | T)])),
               "n": ("n.o", define("_nobody"))}
    return archive([members[k] for k in order], **kw)


def test_archive_in_the_order_of_the_references(ld):
    o = ok(ld("m.o", "l.a", files={"m.o": ref("_f"), "l.a": lib("fnghn" [:4], ranlib=True)}))
    assert aout.words(o.text) == [2, 1, 6, 2, 10, 3] and "_nobody" not in symbols(o)


def test_backward_references_need_a_table_of_contents(ld):
    files = {"m.o": ref("_f"), "l.a": lib("hgf")}
    o = ok(ld("m.o", "l.a", files=files))
    # f in the first pass, g in the second, h in the third
    assert aout.words(o.text) == [2, 1, 6, 2, 10, 3]
    files["l.a"] = lib("hgf", ranlib=False)
    r = ld("m.o", "l.a", files=files)
    assert r.status == 1 and "no table of contents; add one using ranlib(1)" in r.output
    assert "Undefined:\n_g\n" in r.output and not r.executable()


def test_without_table_of_contents(ld):
    r = ld("m.o", "l.a", files={"m.o": ref("_f"), "l.a": lib("fnghn"[:4], ranlib=False)})
    assert r.status == 0 and "no table of contents" in r.output
    assert aout.words(r.obj().text) == [2, 1, 6, 2, 10, 3]


def test_mutual_references_between_members(ld):
    a = obj(text=[0], symbols=[sym("_b", X | U), sym("_a", X | T)], trel=[EXT0])
    b = obj(text=[0, 0], symbols=[sym("_a", X | U), sym("_b", X | T)], trel=[EXT0, EXT0])
    for members in ([("a.o", a), ("b.o", b)], [("b.o", b), ("a.o", a)]):
        o = ok(ld("m.o", "l.a", files={"m.o": ref("_a"), "l.a": archive(members)},
                  directory=str(ld.tmp / members[0][0])))
        assert set(symbols(o)) == {"_a", "_b"} and len(o.text) == 8


def test_two_archives_and_the_order_on_the_command_line(ld):
    files = {"m.o": ref("_f"), "1.a": archive([("f.o", ref("_g")[:])]), "2.a": archive([("g.o", define("_g"))])}
    files["1.a"] = archive([("f.o", obj(text=[0], symbols=[sym("_g", X | U), sym("_f", X | T)], trel=[EXT0]))])
    ok(ld("m.o", "1.a", "2.a", files=files))
    r = ld("m.o", "2.a", "1.a", files=files)
    assert r.status == 1 and "_g" in r.output


def test_table_of_contents_out_of_date(ld):
    r = ld("m.o", "l.a", files={"m.o": ref("_f"), "l.a": lib("fgh", date=1)})
    assert r.status == 0 and "table of contents for archive is out of date; rerun ranlib(1)" in r.output
    assert aout.words(r.obj().text) == [2, 1, 6, 2, 10, 3]


@pytest.mark.parametrize("ranlib", [True, False], ids=["ranlib", "plain"])
def test_long_member_names_of_odd_length(ld, ranlib):
    """the data of such a member starts at an odd offset"""
    members = [("member_of_19_char.o", obj(text=[0, 5], symbols=[sym("_g", X | U), sym("_f", X | T)], trel=[EXT0, 0])),
               ("another_member_of_27_ch.o", obj(data=[9], symbols=[sym("_g", X | D)])),
               ("x.o", define("_x"))]
    assert all(len(n) % 2 for n, _ in members[:2])
    r = ld("m.o", "u.o", "l.a", files={"m.o": ref("_f"), "u.o": ref("_x"), "l.a": archive(members, ranlib=ranlib)})
    assert r.status == 0, r.output
    o = r.obj()
    assert aout.words(o.text) == [4, 8, 10, 5, 0x1111] and aout.words(o.data) == [9]


def big(prefix, count, kind=D):
    """`count` symbols with names of 32 characters: a string table above 8192 bytes"""
    names = ["_%s%03d_%s" % (prefix, k, "n" * (27 - len(prefix))) for k in range(count)]
    assert len(names[0]) == 32
    return names, obj(data=list(range(count)), symbols=[sym(n, X | kind, 2 * k) for k, n in enumerate(names)])


def test_string_tables_above_8192_bytes(ld):
    """they are not held in memory: an object, members of an archive and the table of contents"""
    an, a = big("a", 300)
    bn, b = big("b", 300)
    cn, c = big("c", 300)
    library = archive([("b.o", b)])
    near = [n for n in bn if 33 <= -library.index(n.encode()) % 4096 < 64][0]       # ends a block of the table of contents
    use = [an[7], an[299], near, cn[5]]                 # near alone makes ld load b.o
    m = obj(text=[0] * 4, symbols=[sym(n, X | U) for n in use], trel=[aout.reloc(aout.R_EXT, k) for k in range(4)])
    files = {"m.o": m, "a.o": a, "1.a": library, "2.a": archive([("c.o", c)])}
    o = ok(ld("m.o", "a.o", "1.a", "2.a", files=files))
    assert aout.words(o.text) == [8 + 14, 8 + 598, 8 + 600 + 2 * bn.index(near), 8 + 1200 + 10]
    files["1.a"] = archive([("b.o", b)], ranlib=False)
    files["2.a"] = archive([("c.o", c)], ranlib=False)
    r = ld("m.o", "a.o", "1.a", "2.a", files=files)
    assert r.status == 0 and r.obj().text == o.text, r.output


def test_two_large_tables_of_contents(ld):
    """the names of the second table start in the block (4096 bytes) in which those of the first one end"""
    an, a = big("a", 260)
    rng = random.Random(1)                              # mixed names: similar ones cluster in the hash table
    names = ["_" + "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(7)) for _ in range(1100)]
    assert len(set(names)) == 1100
    s = obj(data=list(range(1100)), symbols=[sym(n, X | D, 2 * k) for k, n in enumerate(names)])
    files = {"m.o": ref(names[0]), "1.a": archive([("a.o", a)]), "2.a": archive([("s.o", s)])}
    assert (72 + 8 * 260 + 4 + 33 * 260) // 4096 == (72 + 8 * 1100) // 4096         # the premise
    ok(ld("m.o", "1.a", "2.a", files=files))


def test_l_and_L(ld, newld):
    d = str(ld.tmp / "l")
    files = {"m.o": ref("_f"), "d/libfoo.a": lib("fgh")}
    ok(ld("m.o", "-Ld", "-lfoo", files=files, directory=d))
    r = ld("m.o", "-lfoo", directory=d)
    assert r.status != 0 and "cannot open" in r.output
    os.makedirs(ld.tmp / "lib")
    (ld.tmp / "lib" / "libfoo.a").write_bytes(lib("fgh"))
    status, output = tc.run_guest(newld, ["m.o", "-lfoo"], d, mounts={"/lib": str(ld.tmp / "lib")})
    assert status == 0, output                  # /lib is one of the default directories
    r = ld("-L", "m.o", directory=d)
    assert r.status != 0 and "pathname missing" in r.output


# ---- options

def locals_object():
    return obj(text=[1], symbols=[sym("_main", X | T), sym("L12", T), sym("$1", T), sym("~f", T), sym("r", aout.N_REG, 5)])


def names_of(o):
    return [s.name for s in o.symbols]


@pytest.mark.parametrize("flags, expected", [
    ([], ["m.o", "L12", "$1", "~f", "r", "_main"]),
    (["-X"], ["m.o", "$1", "~f", "r", "_main"]),
    (["-x"], ["_main"]),
    (["-s"], []),
    (["-S"], ["m.o", "L12", "$1", "~f", "_main"]),
])
def test_discarding_symbols(ld, flags, expected):
    o = ok(ld(*flags, "m.o", files={"m.o": locals_object()}))
    assert names_of(o) == expected and o.text == b"\0\1"


def test_magic_numbers_and_rounding(ld):
    files = {"a.o": obj(text=[1, 2, 3], data=[0, 0], symbols=[sym("_d", X | D, 6), sym("_u", X | U)],
                        drel=[aout.reloc(aout.R_EXT, 1), aout.reloc(aout.R_DATA)]),
             "b.o": obj(data=[7], symbols=[sym("_u", X | D, 0)])}
    for flags, magic, text, address in (([], 0xE807, 6, 6), (["-i"], 0xE811, 6, 0), (["-z"], 0xE811, 6, 0),
                                        (["-n"], 0xE810, 4096, 4096), (["-n", "-i"], 0xE811, 6, 0),
                                        (["-O"], 0xE805, 6, 6)):
        o = ok(ld(*flags, "a.o", "b.o", files=files))
        assert (o.magic, len(o.text), symbols(o)["_d"][1]) == (magic, text, address), flags
        assert aout.words(o.data)[0] == address + 4, flags
        assert o.text[:6] == aout.pack_words([1, 2, 3]) and not any(o.text[6:])


def test_o_u_e_D_M_t_q_v(ld):
    files = {"m.o": define("_start"), "l.a": archive([("f.o", define("_forced")), ("e.o", define("_other"))])}
    r = ld("-o", "out", "m.o", "l.a", files=files)
    assert r.status == 0 and r.executable("out") and not r.exists("a.out") and "_forced" not in symbols(r.obj("out"))
    o = ok(ld("-u", "_forced", "m.o", "l.a", files=files))
    assert "_forced" in symbols(o) and "_other" not in symbols(o)
    o = ok(ld("-e", "_other", "m.o", "l.a", files=files))
    assert o.entry == symbols(o)["_other"][1] | 1 == 3
    r = ld("-e", "_data", "d.o", files={"d.o": define("_data", kind=D)})
    assert r.status == 2 and "entry point not in text" in r.output
    o = ok(ld("-i", "m.o", "-D", "10", files=files))
    assert aout.words(o.data) == [0] * 5
    r = ld("-D", "1", "d.o", "-D", "0", files={"d.o": define("_data", kind=D)})
    assert r.status != 0 and "-D: too small" in r.output
    r = ld("-M", "-u", "_forced", "m.o", "l.a", files=files)
    assert r.status == 0 and r.output.splitlines() == ["m.o", "l.a", "\tf.o"], r.output
    r = ld("-t", "-v", "m.o", files=files)
    assert "m.o:" in r.output and "ld: nswaps:" in r.output
    r = ld("-q", "r.o", files={"r.o": ref("_nothing")})
    assert r.status == 1 and r.output == "" and not r.executable()
    for bad, message in ((["-o"], "-o where?"), (["-u"], "arg missing"), (["-A"], "bad flag A"), (["-Y"], "Not in overlay")):
        r = ld(*bad)
        assert r.status != 0 and message in r.output, (bad, r.output)
    assert ld().status == 4
    r = ld("no.o")
    assert r.status != 0 and "cannot open" in r.output and not r.exists("a.out")


def test_overlays_are_refused(ld):
    """until plan M1.3 no file is better than a wrong one"""
    files = {"a.o": define("_a"), "b.o": define("_b")}
    for args in (["-i", "a.o", "-Z", "b.o", "-Y"], ["-n", "-Z", "a.o", "b.o"]):
        r = ld(*args, files=files)
        assert r.status != 0 and "-Z: overlays are not supported for the z8001 yet" in r.output, r.output
        assert not r.exists("a.out") and not r.exists("l.out")


# ---- errors

def test_undefined(ld):
    r = ld("a.o", files={"a.o": obj(text=[0, 0], symbols=[sym("_one", X | U), sym("_two", X | U)],
                                    trel=[EXT0, aout.reloc(aout.R_EXT, 1)])})
    assert r.status == 1 and r.output == "Undefined:\n_one\n_two\n" and not r.executable()
    assert r.obj().flag == 0                    # it can be linked again


def test_multiply_defined(ld):
    for kind in (D, B):
        r = ld("a.o", "b.o", files={"a.o": define("_v", kind=kind), "b.o": define("_v", kind=kind)})
        assert r.status == 2 and r.output == "_v: ld:b.o: multiply defined\n" and not r.executable(), r.output
    r = ld("a.o", "b.o", files={"a.o": define("_v", kind=D), "b.o": define("_v", kind=A, value=3)})
    assert r.status == 2 and "multiply defined" in r.output


def test_text_defined_twice_is_not_reported(ld):
    """behaviour of ld of 2.11BSD (kept): the first definition is used, without a message"""
    o = ok(ld("m.o", "a.o", "b.o", files={"m.o": ref("_f"), "a.o": define("_f"), "b.o": define("_f")}))
    assert symbols(o)["_f"] == (X | T, 2) and aout.words(o.text)[0] == 2


@pytest.mark.parametrize("kind, what", [(T, "text"), (D, "data"), (B, "bss"), (U, "bss")])
def test_more_than_64_kb(ld, kind, what):
    if kind == U:
        files = {"%d.o" % k: obj(symbols=[sym("_c%d" % k, X | U, 40000)]) for k in range(2)}
    else:
        files = {"%d.o" % k: define("_s%d" % k, kind=kind, words=20000) for k in range(2)}
    r = ld("-i", "0.o", "1.o", files=files)
    assert r.status != 0 and "%s overflow" % what in r.output and not r.executable(), r.output


def test_too_big_for_the_type(ld):
    files = {"d.o": define("_d", kind=D, words=29000)}
    r = ld("-i", "d.o", files=files)
    assert r.status == 2 and "too big for type e811" in r.output.lower() and not r.executable()


def test_wrong_input(ld):
    for data, message in ((b"\1\7" + bytes(30), "bad magic number"),
                          (aout.write(aout.Object(text=b"\0\0", flag=1, symbols=[sym("_a", X | T)])), "No relocation bits"),
                          (aout.write(aout.Object(text=b"\0\0")), "no namelist")):
        r = ld("x.o", files={"x.o": data})
        assert r.status != 0 and message in r.output, r.output


# ---- names

@pytest.mark.parametrize("length", [9, 32, 33])
def test_names_that_differ_at_one_character(ld, length):
    """equal from character 33 on, different before"""
    a, b = ("_" + "n" * (length - 2) + c for c in "ab")
    r = ld("m.o", "a.o", "b.o", files={"m.o": obj(text=[0], symbols=[sym(b, X | U)], trel=[EXT0]),
                                      "a.o": define(a, kind=D), "b.o": define(b, kind=D)})
    if length <= 32:
        o = ok(r)
        assert symbols(o)[a] == (X | D, 2) and symbols(o)[b] == (X | D, 4) and aout.words(o.text) == [4]
    else:
        assert r.status == 2 and r.output.startswith(a[:32] + ": ") and "multiply defined" in r.output, r.output
        assert set(symbols(r.obj())) == {a[:32]}


# ---- limits

def many(count, per=200):
    """objects with `count` absolute symbols of mixed names (equal names would cluster the hash table)"""
    rnd = random.Random(2000)
    names = set()
    while len(names) < count + 3:
        names.add("_" + "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz_") for _ in range(rnd.randrange(3, 14))))
    names = sorted(names - {"_end", "_etext", "_edata"})
    rnd.shuffle(names)
    return {"%02d.o" % k: obj(symbols=[sym(n, X | A, i) for i, n in enumerate(names[:count][k * per:(k + 1) * per])])
            for k in range((count + per - 1) // per)}, names[:count]


def test_2000_external_symbols(ld):
    files, names = many(2000)
    o = ok(ld(*sorted(files), files=files, timeout=400))
    assert len(symbols(o)) == 2000 and symbols(o)[names[1999]] == (X | A, 199)
    files, _ = many(2001)
    r = ld(*sorted(files), files=files, timeout=400)
    assert r.status != 0 and "symbol table overflow" in r.output


# ---- counter-checks: each of these mistakes must be seen

BROKEN = {
    "bss relocated as data": ([("case RBSS:\n\t\t\tt += cbrel;", "case RBSS:\n\t\t\tt += cdrel;")],
                              "test_against_the_model"),
    "first common size": ([("if (cursym.n_value > sp->n_value) {", "if (sp->n_value == 0) {")],
                          "test_largest_common_size_wins"),
    "names of 8 characters": ([("#define\tNNAMESIZE 32", "#define\tNNAMESIZE 8")], "test_names_that_differ"),
    "words of a long swapped": ([("step(tp->ran_off);", "step((tp->ran_off << 16) + (tp->ran_off >> 16));")],
                                "test_backward_references"),
    "odd offsets": ([("n = which == STRINGS || which == STRINGS2 ? 0 : (int)aloc & 1;", "n = 0;")],
                    "test_long_member_names"),
    "long name not skipped": ([("len += chdr.lname;", ";")], "test_long_member_names"),
}


def check_one(name, run, tmp):
    """the part of the tests above that the mistake `name` must break"""
    if name == "bss relocated as data":
        files = [obj(data=[0, 0, 0], bss=4, symbols=[sym("x", T)]),
                 obj(text=[2], bss=2, trel=[aout.reloc(aout.R_BSS)], symbols=[sym("a", T)])]
        r = run("0.o", "1.o", files={"0.o": files[0], "1.o": files[1]})
        return aout.words(r.obj().text) == ldmodel.link(files)[1]
    if name == "first common size":
        r = run("0.o", "1.o", files={"%d.o" % k: obj(symbols=[sym("_c", X | U, n)]) for k, n in enumerate((2, 8))})
        return r.obj().bss == 8
    if name == "names of 8 characters":
        r = run("a.o", "b.o", files={"a.o": define("_nnnnnnna", kind=D), "b.o": define("_nnnnnnnb", kind=D)})
        return r.status == 0
    if name == "words of a long swapped":
        r = run("m.o", "l.a", files={"m.o": ref("_f"), "l.a": lib("hgf")})
    else:
        members = [("member_of_19_char.o", define("_f", kind=D)), ("x.o", define("_x"))]
        r = run("m.o", "u.o", "l.a", files={"m.o": ref("_f"), "u.o": ref("_x"),
                                           "l.a": archive(members, ranlib=name == "odd offsets")})
    return r.status == 0 and r.exists("a.out") and r.executable() and "ndefined" not in r.output


@pytest.mark.parametrize("name", BROKEN)
def test_a_broken_loader_is_seen(c1tools, newld, tmp_path, name):
    broken = tc.build_ld(c1tools, str(tmp_path / "build"), edits={"ld.c": BROKEN[name][0]})
    for program, expected in ((newld, True), (broken, False)):
        where = tmp_path / str(expected)

        def run(*args, files=None):
            return guest(program, str(where), *args, files=files)

        try:
            assert check_one(name, run, tmp_path) is expected, BROKEN[name][1]
        except (OSError, aout.FormatError):
            assert not expected


@pytest.mark.parametrize("name, edit, check", [
    ("bytes counted as words", ("if	(which != STRINGS && which != STRINGS2)", "if	(which != STRINGS)"),
     test_string_tables_above_8192_bytes),
    ("block of the old buffer", ("sp->bno = -1;	/* the new buffer holds nothing */", ";"),
     test_two_large_tables_of_contents),
])
def test_string_buffer_mistakes_are_seen(c1tools, tmp_path, name, edit, check):
    broken = tc.build_ld(c1tools, str(tmp_path / "build"), edits={"ld.c": [edit]})

    def run(*args, files=None, **kw):
        return guest(broken, str(tmp_path / "run"), *args, files=files, **kw)

    with pytest.raises((AssertionError, OSError, aout.FormatError)):
        check(run)
