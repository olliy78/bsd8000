"""The run time routines of c1 (usr/src/lib/libc/z8001/gen) against host arithmetic (plan M1.2): every routine that c1
can call, on edge values and on random ones, with the registers r8 to r15 checked and r0 to r7 full of garbage
(tests/data/helpers).  The table of the routines is in doc/ccom.md."""
import os
import random
import struct

import pytest

import c1util
import tc

pytestmark = pytest.mark.system
DATA = os.path.join(tc.env.ROOT, "tests", "data", "helpers")
EDGES = (0, 1, -1, 2, 3, 7, 127, 128, 255, 0x1234, 0x7fff, 0x8000, 0xfffe, 0xffff, 0x10000, 100000, 0x7fffffff,
         0x80000000, 0xffff0000, 0xffffffff, -128, -32768)
RANDOM = 2000
# name -> kind of probe.c (how the arguments are passed)
LONG2, LONGP, INT2, INTP, CHARP, ULTOF = range(6)
ROUTINES = {"lmul": LONG2, "ldiv": LONG2, "lrem": LONG2, "almul": LONGP, "aldiv": LONGP, "alrem": LONGP,
            "uldiv": LONG2, "ulrem": LONG2, "ualdiv": LONGP, "ualrem": LONGP, "udiv": INT2, "urem": INT2,
            "uadiv": INTP, "uarem": INTP, "sdivb": CHARP, "sremb": CHARP, "sshrb": CHARP, "sudivb": CHARP,
            "suremb": CHARP, "sushrb": CHARP, "udivb": CHARP, "uremb": CHARP, "ushrb": CHARP, "ultof": ULTOF}
SHIFTS = ("sshrb", "sushrb", "ushrb")


def signed(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def divide(a, b):
    """C division: truncation towards zero -> (quotient, remainder)"""
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q, a - q * b


def model(name, a, b):
    """-> (result, what is left in the lvalue or None), or None where C defines nothing.  Results: long routines 32
    bits, int routines 16 bits; lvalue of char routines: the byte."""
    if name in ("lmul", "almul"):
        r = a * b & 0xffffffff
        return r, r if name[0] == "a" else None
    if name in ("ldiv", "lrem", "aldiv", "alrem"):
        x, y = signed(a, 32), signed(b, 32)
        if y == 0 or (y == -1 and x == -(1 << 31)):
            return None
        r = divide(x, y)[name.endswith("rem")] & 0xffffffff
        return r, r if name[0] == "a" else None
    if name in ("uldiv", "ulrem", "ualdiv", "ualrem"):
        x, y = a & 0xffffffff, b & 0xffffffff
        if not y:
            return None
        r = x % y if name.endswith("rem") else x // y
        return r, r if "a" in name[:2] and name[1] == "a" else None
    if name in ("udiv", "urem", "uadiv", "uarem"):
        x, y = a & 0xffff, b & 0xffff
        if not y:
            return None
        r = x % y if name.endswith("rem") else x // y
        return r, r if name[1] == "a" else None
    # the char routines: op(&c, n), n an int
    c, n = a & 0xff, b & 0xffff
    if name in SHIFTS:
        if n > 16:
            return None
        v = signed(c, 8) if name == "sshrb" else signed(c, 8) & 0xffff if name == "sushrb" else c
        r = v >> n & 0xffff
        return r, r & 0xff
    if not n:
        return None
    if name in ("sdivb", "sremb"):
        q, rem = divide(signed(c, 8), signed(n, 16))
        r = signed(q & 0xff, 8) if name == "sdivb" else rem
        return r & 0xffff, (q if name == "sdivb" else rem) & 0xff
    x = signed(c, 8) & 0xffff if name.startswith("su") else c
    r = x % n if name.endswith("remb") else x // n
    return r, r & 0xff


def operands(name, rng):
    """-> [(a, b)] of 32 bit words: all pairs of edge values, all shift counts and random values"""
    kind = ROUTINES[name]
    pairs = [(a, b) for a in EDGES for b in EDGES]
    if name in SHIFTS:
        pairs = [(a, n) for a in list(range(256)) for n in range(33)]
    for _ in range(RANDOM + 300):
        a = rng.getrandbits(rng.choice((4, 8, 15, 16, 17, 31, 32)))
        b = rng.getrandbits(rng.choice((1, 4, 8, 15, 16, 17, 31, 32)))
        if rng.random() < 0.2:
            a = -a
        if rng.random() < 0.2:
            b = -b
        if name in SHIFTS:
            b = rng.randrange(17)
        pairs.append((a, b))
    return [(a & 0xffffffff, b & 0xffffffff) for a, b in pairs]


def check(name, program, directory, rng):
    """run one routine -> the number of compared records; AssertionError with the first difference"""
    kind = ROUTINES[name]
    pairs = operands(name, rng)
    if kind in (CHARP, INT2, INTP):
        pairs = [(a & (0xff if kind == CHARP else 0xffff), b & 0xffff) for a, b in pairs]
    os.makedirs(str(directory), exist_ok=True)
    with open(os.path.join(str(directory), "in"), "wb") as f:
        f.write(b"".join(struct.pack(">II", a, b) for a, b in pairs))
    status, output = tc.run_guest(str(program), [str(kind), name, "in", "out"], str(directory), timeout=120)
    assert status == 0, (name, status, output[-1000:])
    with open(os.path.join(str(directory), "out"), "rb") as f:
        out = f.read()
    assert len(out) == 12 * len(pairs), (name, len(out), len(pairs))
    compared = 0
    for k, (a, b) in enumerate(pairs):
        r0, r1, left, bad, _ = struct.unpack(">HHIHH", out[12 * k:12 * k + 12])
        assert bad == 0, "%s(%#x, %#x): registers lost, mask %#x (bits 0-5 r8-r13, 6 r14, 7 r15)" % (name, a, b, bad)
        if kind == ULTOF:
            got = struct.unpack(">d", struct.pack(">II", r0 << 16 | r1, left))[0]
            assert got == float(a), "ultof(%#x) = %r" % (a, got)
            compared += 1
            continue
        want = model(name, a, b)
        if want is None:
            continue
        compared += 1
        got = r0 << 16 | r1 if kind in (LONG2, LONGP) else r0
        assert got == want[0], "%s(%#x, %#x) = %#x, expected %#x" % (name, a, b, got, want[0])
        if want[1] is not None:
            assert left == want[1], "%s(%#x, %#x) left %#x, expected %#x" % (name, a, b, left, want[1])
    return compared


def build(tools, directory):
    """probe.c and probe.s with the helper archive of `tools` -> path of the program"""
    with open(os.path.join(DATA, "probe.c")) as f:
        c = f.read()
    with open(os.path.join(DATA, "probe.s")) as f:
        s = f.read()
    return c1util.build(tools, str(directory), {"probe.c": c, "pr.s": s})


@pytest.fixture(scope="module")
def program(c1tools, tmp_path_factory):
    return build(c1tools, tmp_path_factory.mktemp("probe"))


@pytest.mark.parametrize("name", sorted(ROUTINES))
def test_routine(program, tmp_path, name):
    done = check(name, program, tmp_path, random.Random("helpers " + name))
    assert done >= RANDOM, done


def test_every_routine_c1_calls_is_tested():
    """the names in the code generator of c1 are those of the table above (and csv, cret, fltused of every module)"""
    import re
    d = os.path.join(tc.env.ROOT, "usr", "src", "lib", "ccom", "z8001")
    found = set()
    for n in ("c10.c", "c11.c", "c13.c", "c14.c"):
        with open(os.path.join(d, n)) as f:
            found |= set(re.findall(r'"_([a-z]+)"', f.read()))
    assert found == set(ROUTINES)


def test_routines_come_from_this_tree(c1tools, tmp_path):
    """a libc without csv and cerror-free: the program still links, so no routine is taken from the seed libc"""
    import aout
    members = aout.read_archive(tc._read(c1tools.libc))
    kept = [m for m in members if m.name != "csv.o"]
    assert len(kept) == len(members) - 1
    path = tmp_path / "libc.a"
    path.write_bytes(aout.write_archive(kept, seed=True))
    assert c1util.compile_and_run(c1tools.replace(libc=str(path)), tmp_path / "run",
                                  'main() { long a; a = 100000L; printf("%ld\\n", a / 7); exit(0); }\n') == "14285\n"


# ---- counter-checks: a broken routine is found

BROKEN = {
    # 32 / 16 divide instead of 64 / 32: the quotient does not fit for large dividends
    "udiv": ("udiv", "udiv.s", [("\tld\tr5,%4(SP)\n\tdivl\trq0,rr4\n\tld\tr2,r3\n\tret\nend _udiv",
                                 "\tld\tr5,%4(SP)\n\tdiv\trr2,r5\n\tld\tr2,r3\n\tret\nend _udiv")]),
    # without the correction of the halved division
    "uldiv": ("uldiv", "uldiv.s", [("\tsubl\trr0,rr4\n\tset\tr3,#0\n", "\tsubl\trr0,rr4\n")]),
    # the dividend is not sign extended
    "ldiv": ("ldiv", "ldiv.s", [("\textsl\trq0\n\tdivl\trq0,%6(SP)\n\tret\nend _ldiv",
                                 "\txor\tr0,r0\n\txor\tr1,r1\n\tdivl\trq0,%6(SP)\n\tret\nend _ldiv")]),
    # zero instead of sign extension of the byte
    "sdivb": ("sdivb", "cdiv.s", [("\tldb\trl3,@r6\n\textsb\tr3\n\texts\trr2\n\tdiv\trr2,%4(SP)\n\textsb\tr3\n",
                                   "\tldb\trl3,@r6\n\tclrb\trh3\n\texts\trr2\n\tdiv\trr2,%4(SP)\n\textsb\tr3\n")]),
    # a routine that loses a register variable
    "almul": ("almul", "ldiv.s", [("_almul:\n\tld\tr6,%2(SP)\n", "_almul:\n\tld\tr8,%2(SP)\n\tld\tr6,%2(SP)\n")]),
}


@pytest.mark.parametrize("which", sorted(BROKEN))
def test_counter_check(c1tools, tmp_path, which):
    name, source, edits = BROKEN[which]
    helpers = tc.build_helpers(c1tools, str(tmp_path / "libz"), edits={source: edits})
    program = build(c1tools.replace(helpers=helpers), tmp_path / "probe")
    with pytest.raises(AssertionError, match="registers lost" if which == "almul" else r"\) = |left"):
        check(name, program, tmp_path / "run", random.Random("helpers " + name))


def test_counter_check_csv(c1tools, tmp_path):
    """csv that saves one register less: a caller loses r8"""
    helpers = tc.build_helpers(c1tools, str(tmp_path / "libz"),
                               edits={"csv.s": [("ldm\tr8,%FFF4(r5),#7", "ldm\tr9,%FFF6(r5),#6")]})
    text = """f() { register int a, b, c, d, e, g; a = b = c = d = e = g = 2; return(a + b + c + d + e + g); }
main() { register int r, s, t, u, v, w; r = s = t = u = v = w = 7; f(); printf("%d\\n", r + s + t + u + v + w); exit(0); }
"""
    good = c1util.compile_and_run(c1tools, tmp_path / "good", text)
    bad = c1util.compile_and_run(c1tools.replace(helpers=helpers), tmp_path / "bad", text)
    assert good == "42\n" and bad != good, (good, bad)
