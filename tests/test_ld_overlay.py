"""ld -Z and -Y on synthetic objects (plan M1.3): the layout against the model of tests/ldmodel.py, the limits exactly
at and one above, messages."""
import concurrent.futures
import random

import pytest

import aout
import ldmodel
import tc
from objutil import B, D, T, U, X, guest, obj, ref, sym, symbols

pytestmark = pytest.mark.system
CASES = 100


def arguments(groups):
    """[(overlay, bytes)] -> (ld arguments, {file name: bytes})"""
    args, files, current = [], {}, 0
    for k, (ov, data) in enumerate(groups):
        if ov != current:
            args.append("-Z" if ov else "-Y")
            current = ov
        name = "%02d.o" % k
        args.append(name)
        files[name] = data
    if current:
        args.append("-Y")
    return args, files


def compare(program, directory, groups, mode, kernel=False):
    """link and compare with the model -> None or the difference"""
    args, files = arguments(groups)
    r = guest(program, str(directory), "-" + mode, *(["-k"] if kernel else []), *args, files=files)
    magic, text, overlays, max_ovl, data, bss, values = ldmodel.link_overlaid(groups, mode, kernel)
    if r.status != 0:
        return "status %s: %s" % (r.status, r.output)
    problems = aout.check(r.directory + "/a.out")
    if problems:
        return problems
    o = r.obj()
    for what, got, want in (("magic", o.magic, magic), ("max_ovl", o.max_ovl, max_ovl),
                            ("text", aout.words(o.text), text), ("data", aout.words(o.data), data), ("bss", o.bss, bss),
                            ("overlays", [aout.words(v) for v in o.overlays], overlays),
                            ("symbols", {n: v for n, (_, v) in symbols(o).items()}, values)):
        if got != want:
            return "%s: %r instead of %r" % (what, got, want)
    for name, (_, _) in symbols(o).items():
        s = [s for s in o.symbols if s.name == name][0]
        ov = [n for n, f in groups for t in aout.read(f).symbols if t.name == name and t.type == X | T]
        if ov and s.ovly != ov[0]:
            return "%s: overlay %d instead of %d" % (name, s.ovly, ov[0])


def cases(mode):
    rnd = random.Random(1300 + ord(mode))
    return [ldmodel.random_overlaid(rnd) for _ in range(CASES)]


def differences(program, tmp_path, mode, count=CASES):
    all_cases = cases(mode)[:count]
    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        results = list(pool.map(lambda k: compare(program, tmp_path / str(k), all_cases[k], mode), range(count)))
    return [(k, r) for k, r in enumerate(results) if r]


@pytest.mark.parametrize("mode", ["i", "n"])
def test_against_the_model(newld, tmp_path, mode):
    assert differences(newld, tmp_path, mode) == []


def test_the_random_programs_use_every_case():
    counts = dict.fromkeys(("thunks", "static", "direct", "data", "overlays15"), 0)
    for mode in "in":
        for groups in cases(mode):
            _, text, overlays, _, _, _, _ = ldmodel.link_overlaid(groups, mode)
            counts["thunks"] += sum(1 for w in text if w == ldmodel.PUSH) > 0
            counts["overlays15"] += bool(overlays[14])
            for ov, f in groups:
                o = aout.read(f)
                words = aout.words(o.text)
                for i, r in enumerate(o.trel):
                    if ov and i and words[i - 1] == ldmodel.CALL and not o.trel[i - 1] and r & aout.R_SEG == aout.R_EXT:
                        counts["direct"] += 1
                    if ov and r & aout.R_SEG == aout.R_TEXT and \
                            any(s.value == words[i] and s.type == T for s in o.symbols if s.name[:1] == "_"):
                        counts["static"] += 1
                counts["data"] += any(r & aout.R_SEG == aout.R_TEXT for r in o.drel) and ov > 0
    assert all(v > 20 for v in counts.values()), counts


# ---- limits

@pytest.fixture
def ld(newld, tmp_path):
    count = [0]

    def run(groups, mode="i", timeout=120):
        count[0] += 1
        args, files = arguments(groups)
        return guest(newld, str(tmp_path / str(count[0])), "-" + mode, *args, files=files, timeout=timeout)
    return run


HANDLERS = (0, ldmodel.handlers())      # 30 bytes of text


def text(n, name=None):
    """an object with n bytes of text"""
    return obj(text=[0] * (n // 2), symbols=[sym(name, X | T)] if name else [sym("L1", T)])


def ok(r):
    assert r.status == 0 and r.executable(), (r.status, r.output)
    return r.obj()


def refused(r, message):
    assert r.status != 0 and message.lower() in r.output.lower() and not r.executable(), (r.status, r.output)


def test_base_and_overlay_in_64_kb(ld):
    """the base ends on a page; together with the largest overlay it has 65536 bytes"""
    o = ok(ld([HANDLERS, (0, text(0x8000 - 30)), (1, text(0x8000)), (2, text(100))]))
    assert (len(o.text), o.max_ovl) == (0x8000, 0x8000)
    refused(ld([HANDLERS, (0, text(0x8000 - 30)), (1, text(0x8002))]), "base and overlay")
    refused(ld([HANDLERS, (0, text(0x8000 - 28)), (1, text(0x8000))]), "base and overlay")


def test_largest_overlay(ld):
    o = ok(ld([HANDLERS, (1, text(0xf000))]))
    assert (len(o.text), o.max_ovl, len(o.overlays[0])) == (0x1000, 0xf000, 0xf000)
    refused(ld([HANDLERS, (1, text(0xf002))]), "text overflow: overlay")
    refused(ld([HANDLERS, (1, text(0x8000)), (1, text(0x8000))]), "overflow")


def test_largest_base(ld):
    o = ok(ld([HANDLERS, (0, text(0xf000 - 30)), (1, text(0x1000))]))
    assert (len(o.text), o.max_ovl) == (0xf000, 0x1000)
    refused(ld([HANDLERS, (0, text(0xf000 - 28)), (1, text(0x1000))]), "overflow")


def test_the_thunks_count_for_the_base(ld):
    f = (1, text(2, "_f"))
    use = (0, ref("_f"))                # 2 bytes of base and one thunk of 8
    o = ok(ld([HANDLERS, (0, text(0x1000 - 30 - 2 - 8)), use, f]))
    assert len(o.text) == 0x1000
    o = ok(ld([HANDLERS, (0, text(0x1000 - 30 - 8)), use, f]))
    assert len(o.text) == 0x2000 and symbols(o)["_f"][1] == 0x1000 - 6


def test_data_and_bss(ld):
    """separate I and D: 56 KB of data and bss, whatever the text is"""
    def data(n):
        return (0, obj(data=[0] * 8, bss=n - 16, symbols=[sym("_d", X | D)]))
    o = ok(ld([HANDLERS, data(0xe000), (1, text(0xf000))]))
    assert len(o.data) + o.bss == 0xe000
    refused(ld([HANDLERS, data(0xe002), (1, text(0x1000))]), "too big for type e831")


def test_text_and_data_in_one_space(ld):
    """-n: base, overlays and data with bss in 56 KB"""
    def data(n):
        return (0, obj(bss=n, symbols=[sym("_d", X | B)]))
    o = ok(ld([HANDLERS, data(0xc000), (1, text(2))], mode="n"))
    assert (o.magic, symbols(o)["_d"][1]) == (aout.A_MAGIC5, 0x2000)
    refused(ld([HANDLERS, data(0xc002), (1, text(2))], mode="n"), "too big for type e830")


def test_15_overlays(ld):
    fifteen = [HANDLERS] + [(k, text(2, "_f%d" % k)) for k in range(1, 16)]
    o = ok(ld(fifteen))
    assert [len(v) for v in o.overlays] == [4096] * 15
    refused(ld(fifteen + [(16, text(2))]), "overlays")


def functions(count, prefix, base=0):
    """an object with `count` functions and one that takes the address of each of them"""
    rnd = random.Random(prefix)
    names = set()
    while len(names) < count:
        names.add("_" + "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(10)))
    names = sorted(names)
    f = obj(text=[0] * count, symbols=[sym(n, X | T, 2 * k) for k, n in enumerate(names)])
    use = obj(data=[0] * count, symbols=[sym(n, X | U) for n in names],
              drel=[aout.reloc(aout.R_EXT, k) for k in range(count)])
    return f, use


def test_1000_thunks(ld):
    parts = [functions(n, "t%d" % k) for k, n in enumerate((400, 400, 200))]
    groups = [HANDLERS] + [(0, use) for _, use in parts] + [(1, f) for f, _ in parts]
    o = ok(ld(groups, timeout=600))
    assert len(o.text) == 0x2000 and aout.words(o.text).count(ldmodel.PUSH) == 1000
    one, use = functions(1, "more")
    refused(ld(groups + [(1, one)] + [(0, use)], timeout=600), "too many overlay thunks")


def test_400_functions_in_one_file(ld):
    f, use = functions(400, "f")
    ok(ld([HANDLERS, (0, use), (1, f)], timeout=300))
    f, use = functions(401, "f")
    refused(ld([HANDLERS, (0, use), (1, f)], timeout=300), "too many functions in one file")
    ok(ld([HANDLERS, (0, use), (0, f), (1, text(2))], timeout=300))        # no limit in the base


# ---- messages

def test_wrong_use(ld, newld, tmp_path):
    files = {"a.o": text(2, "_a"), "b.o": text(2, "_b"), "h.o": HANDLERS[1]}
    for args, message in ((["-i", "h.o", "-Z", "a.o"], "-Y is missing"),
                          (["-i", "h.o", "-Z", "a.o", "-Y", "-Z", "b.o", "-Y"], "-Z: after -Y"),
                          (["h.o", "-Z", "a.o", "-Y"], "-n or -i must be used with overlays"),
                          (["-i", "-O", "h.o", "-Z", "a.o", "-Y"], "-O cannot be used with overlays"),
                          (["-i", "-Z", "a.o", "-Y"], "ovhndlr1"),
                          (["-i", "h.o", "-e", "_a", "-Z", "a.o", "-Y"], "entry point in overlay")):
        r = guest(newld, str(tmp_path / message.replace(" ", "_").replace("/", "_")), *args, files=files)
        refused(r, message)


@pytest.mark.parametrize("name", ["csv", "cret", "_setjmp", "_longjmp", "ovhndlr1"])
def test_routines_of_the_base(ld, name):
    groups = [] if name == "ovhndlr1" else [HANDLERS]
    r = ld(groups + [(1, text(2, name))])
    refused(r, "must be in the base")
    assert r.output.startswith(name + ": "), r.output


def test_reference_into_a_function(ld):
    """an address inside a function of another overlay, or relative to the place, has no thunk"""
    f = (1, obj(text=[0, 0], symbols=[sym("_f", X | T)]))
    offset = (0, obj(text=[2], symbols=[sym("_f", X | U)], trel=[aout.reloc(aout.R_EXT, 0)]))
    relative = (0, obj(text=[0], symbols=[sym("_f", X | U)], trel=[aout.reloc(aout.R_EXT, 0, True)]))
    for use in (offset, relative):
        refused(ld([HANDLERS, use, f]), "reference into an overlay function")


# ---- counter-checks: each of these mistakes must be seen by the comparison with the model

BROKEN = {
    "call in the same overlay goes through the thunk": ("if (direct && sp->n_ovly == curov) {", "if (0) {"),
    "address taken in the own overlay is the function": ("!direct && !(r&01) && isfent(t)", "0"),
    "call of another overlay goes direct": ("if (direct && sp->n_ovly == curov) {", "if (direct) {"),
    "base behind -Y counts as the last overlay": ("/* what follows is in the base */\n\t\t\tcurov = 0;", ""),
    "overlays not rounded to a page": ("#define\tOVPAD\t07777", "#define\tOVPAD\t077"),
    "symbol without thunk keeps the offset": ("sp->n_value = sp->sovalue + ovbase;", "sp->n_value = sp->sovalue;"),
    "thunk with the wrong handler": ("aovhndlr[thunks[n].th_ovly];", "aovhndlr[1];"),
}


@pytest.mark.parametrize("which", sorted(BROKEN))
def test_counter_check(c1tools, tmp_path, which):
    program = tc.build_ld(c1tools, str(tmp_path / "ld"), edits={"ld.c": [BROKEN[which]]})
    found = differences(program, tmp_path / "run", "i", 30)
    assert found, which
    assert not found[0][1].__str__().startswith("status 139"), found[0]


def test_counter_check_limits(c1tools, tmp_path):
    """without the check of base and overlay a program that cannot be mapped is written"""
    program = tc.build_ld(c1tools, str(tmp_path / "ld"),
                          edits={"ld.c": [("(long)ovbase + (u_int)filhdr.o.max_ovl > 65536L", "0")]})
    args, files = arguments([HANDLERS, (0, text(0x8000 - 30)), (1, text(0x8002))])
    r = guest(program, str(tmp_path / "run"), "-i", *args, files=files)
    with pytest.raises(AssertionError):
        refused(r, "base and overlay")


# ---- the kernel: ld -k (plan M3.2)

def kernel_cases():
    rnd = random.Random(1301)
    return [ldmodel.random_overlaid(rnd, kernel=True) for _ in range(CASES)]


def kernel_differences(program, tmp_path, count=CASES):
    all_cases = kernel_cases()[:count]
    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        results = list(pool.map(lambda k: compare(program, tmp_path / str(k), all_cases[k], "i", True), range(count)))
    return [(k, r) for k, r in enumerate(results) if r]


def test_kernel_thunks_against_the_model(newld, tmp_path):
    assert kernel_differences(newld, tmp_path) == []
    thunked = sum(ldmodel.LDR4IM in ldmodel.link_overlaid(g, "i", True)[1] for g in kernel_cases())
    assert thunked > 50, thunked


def test_kernel_thunk_of_a_call(ld, newld, tmp_path):
    """the twelve bytes of one thunk, spelled out: overlay 2 is segment 6"""
    files = {"k.o": ldmodel.kernel_handler(), "a.o": obj(text=[ldmodel.CALL, 0], symbols=[sym("_f", X | U)],
                                                         trel=[0, aout.reloc(aout.R_EXT, 0)]),
             "f.o": text(2, "_f"), "g.o": text(2)}
    o = ok(guest(newld, str(tmp_path / "k"), "-i", "-k", "k.o", "a.o", "-Z", "g.o", "-Z", "f.o", "-Y", files=files))
    words = aout.words(o.text)
    assert words[:3] == [0, ldmodel.CALL, 6]
    assert words[3:9] == [0x2104, 0x1000, 0x2101, 0x0600, 0x5E08, 0]


def test_kernel_wrong_use(newld, tmp_path):
    files = {"k.o": ldmodel.kernel_handler(), "a.o": text(2, "_a"), "b.o": text(2, "_b"), "c.o": text(2, "_c"),
             "d.o": text(2, "_d")}
    overlays = ["-Z", "a.o", "-Y"]
    cases = ((["-i", "-k", "k.o", "-Z", "a.o", "-Z", "b.o", "-Z", "c.o", "-Z", "d.o", "-Y"], "max is 3"),
             (["-k", "k.o"] + overlays, "needs -i"),
             (["-n", "-k", "k.o"] + overlays, "needs -i"),
             (["-i", "-k", "k.o", "a.o"], "needs -i and overlays"),
             (["-i", "-k", "-r", "k.o"] + overlays, "without -r"),
             (["-i", "k.o", "-Z", "a.o", "-k", "-Y"], "before -Z"),
             (["-i", "-k"] + overlays, "kov"),
             (["-i", "-k", "-Z", "k.o", "-Y"], "kov"))
    for n, (args, message) in enumerate(cases):
        refused(guest(newld, str(tmp_path / str(n)), *args, files=files), message)


KERNEL_BROKEN = {
    "segment of the overlay off by one": ("#define\tKSEG(n)\t(((n) + 4) << 8)", "#define\tKSEG(n)\t(((n) + 5) << 8)"),
    "thunk loads the function into r1": ("#define\tLDR4IM\t0x2104", "#define\tLDR4IM\t0x2101"),
    "thunks of eight bytes": ("thsize = KTHUNKSIZ;", ";"),
}


@pytest.mark.parametrize("which", sorted(KERNEL_BROKEN))
def test_kernel_counter_check(c1tools, tmp_path, which):
    program = tc.build_ld(c1tools, str(tmp_path / "ld"), edits={"ld.c": [KERNEL_BROKEN[which]]})
    assert kernel_differences(program, tmp_path / "run", 30), which
