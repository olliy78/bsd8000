"""The kov, setjmp and longjmp of the kernel source (usr/src/sys/z8001/mch_csv.s, mch_xxx.s, mch_map.s), run on the board model
with a vectored interrupt before every instruction (plan M3.2; doc/experiments/kernel_overlay proved the idea with a
copy of its own).  The test program is compiled and linked with the tools of BSD 8000 (ld -k)."""
import glob
import os
import subprocess

import pytest

import aout
import env
import kbuild
import tc

pytestmark = pytest.mark.system
HARNESS = os.path.join(env.ROOT, "tests", "kov", "harness.cpp")

# the first 256 bytes of the text are left for the vectors of the board model
SOURCES = {
    "start.s": """\
kov_start module
$NONSEGMENTED
#include <machine/memmap.h>
constant
	X	:= external
	W	:= word
	G	:= global
	PR	:= procedure
	E	:= entry
X	_c1	PR
X	_c2	PR
X	_h7	PR
G	pad	PR
E
pad:
""" + "\tnop\n" * 128 + """end pad
G	_t1	PR
E
_t1:
	ld	r15,#%FE00
	call	_c1
	halt
end _t1
G	_t2	PR
E
_t2:
	ld	r15,#%FE00
	call	_c2
	halt
end _t2
G	_vih	PR
E
_vih:
	sub	r15,#16
	ldm	@r14,r0,#8
	ld	r0,#%4000
	ldctl	fcw,r0
	call	_h7
	ld	r0,#%C000
	ldctl	fcw,r0
	ldm	r0,@r14,#8
	add	r15,#16
	iret
end _vih
end kov_start
""",
    "base.c": """\
int result, count;
int cpulvl, upclick;
int jb[10];
c1() { result = f5(3, 4); }
c2() { result = w5() * 10 + f5(1, 2); }
kadd(a, b) { return a + b; }
""",
    "one.c": """\
extern int jb[];
f5(a, b) { return g6(a) * 10 + b; }
w5() { int k; k = 5; if (setjmp(jb)) return k + 50; deep(); return 1; }
""",
    "two.c": """\
g6(a) { return kadd(a, 20); }
deep() { jump(); }
""",
    "three.c": """\
extern int jb[], count;
jump() { longjmp(0xBC0, jb); }        /* 0xBC0: the click of the u page of the board model (2F000) */
h7() { count++; }
""",
}


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    try:
        emu = env.emulator()
    except env.Missing as e:
        pytest.skip(str(e))
    out = str(tmp_path_factory.mktemp("harness") / "harness")
    sources = [HARNESS]
    for pattern in ("core/cards/em/*.cpp", "core/cards/k3526/*.cpp", "core/primitives/z8000.cpp",
                    "core/primitives/z80_*.cpp", "core/bus/*.cpp", "core/logger.cpp"):
        sources += sorted(glob.glob(os.path.join(emu, pattern)))
    r = subprocess.run(["g++", "-std=c++20", "-O1", "-I" + emu] + sources + ["-o", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-4000:]
    return out


@pytest.fixture(scope="module")
def built(c1tools, tmp_path_factory):
    """the objects of a configured kernel that the program needs"""
    d = str(tmp_path_factory.mktemp("kov"))
    tools = kbuild.toolset()
    src = kbuild.stage_sources(d)
    b = kbuild.Builder(src, kbuild.configure(src), tools)
    b.assym()
    b.objects(["mch_csv.o", "mch_map.o", "mch_vars.o", "mch_xxx.o"])
    return b


def closed_in_resume():
    """the instructions of _resume (mch_map.s) before which no interrupt is taken: the ones after "di vi" up to
    "ei vi", and the one after that"""
    with open(os.path.join(env.ROOT, "usr", "src", "sys", "z8001", "mch_map.s"), encoding="ascii") as f:
        body = f.read().split("\n_resume:\n", 1)[1].split("end _resume", 1)[0]
    lines = [x for x in body.split("\n") if x.startswith("\t")]
    return lines.index("\tei\tvi") - lines.index("\tdi\tvi") + 1


def program(b, harness, edits=()):
    """link the test program with the kernel's objects, run it -> [(result, instructions, taken, counted, wrong,
    bad)] of the two entries"""
    for name, text in SOURCES.items():
        with open(os.path.join(b.build, "kov_" + name), "w") as f:
            f.write(text)
        b.compile("kov_" + name, "kov_" + os.path.splitext(name)[0] + ".o")
    if edits:
        path = os.path.join(b.build, "..", "z8001", "mch_csv.s")
        with open(path, encoding="ascii") as f:
            good = f.read()
        bad = good
        for old, new in edits:
            assert old in bad, old
            bad = bad.replace(old, new)
        try:
            with open(path, "w", encoding="ascii") as f:
                f.write(bad)
            b.compile(b.kernel.sources["mch_csv.o"], "mch_csv.o")
        finally:
            with open(path, "w", encoding="ascii") as f:
                f.write(good)
    b.kernel.link, saved = ["kov_start.o", "mch_csv.o", "mch_map.o", "mch_vars.o", "mch_xxx.o", "kov_base.o", "-Z", "kov_one.o",
                            "-Z", "kov_two.o", "-Z", "kov_three.o", "-Y"], b.kernel.link
    try:
        b.link("kov.out")
    finally:
        b.kernel.link = saved
        if edits:
            b.compile(b.kernel.sources["mch_csv.o"], "mch_csv.o")
    with open(os.path.join(b.build, "kov.out"), "rb") as f:
        o = aout.read(f.read())
    value = {s.name: s.value for s in o.symbols if s.type & aout.N_EXT}
    with open(os.path.join(b.build, "assym.h")) as f:
        offset = int(dict(line.split()[1:3] for line in f)["U_KOVSP"])
    args = ["%x" % v for v in (value["_u"] + offset, value["_result"], value["_count"], value["_vih"],
                               value["_t1"], value["_t2"])]
    r = subprocess.run([harness, os.path.join(b.build, "kov.out")] + args, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, (r.returncode, r.stderr)
    return [tuple(int(x) for x in line.split()[1:]) for line in r.stdout.splitlines()]


def test_overlay_calls_and_longjmp_with_an_interrupt_at_each_instruction(built, harness):
    (r1, n1, taken1, counted1, wrong1, bad1), (r2, n2, taken2, counted2, wrong2, bad2) = program(built, harness)
    # f5(3,4) = g6(3) * 10 + 4 = 234; w5() returns 5 + 50 after the longjmp, f5(1,2) = 212
    assert (r1, r2) == (234, 55 * 10 + 212)
    assert (wrong1, bad1, wrong2, bad2) == (0, 0, 0, 0)
    # the second run goes through resume(), which runs with the interrupts off
    for n, taken, counted, off in ((n1, taken1, counted1, 0), (n2, taken2, counted2, closed_in_resume())):
        assert taken == counted and off <= n - taken < off + 5 and n > 50


def test_counter_a_return_stack_entry_used_before_it_is_reserved(built, harness):
    """fill the entry and only then reserve it: an interrupt in between overwrites it"""
    edits = [("	inc	r7,#MM_KRETENTRY\n	ld	_u+U_KOVSP,r7\n", "	inc	r7,#MM_KRETENTRY\n"),
             ("	ld	%FFFE(r7),r6\n", "	ld	%FFFE(r7),r6\n	ld	_u+U_KOVSP,r7\n")]
    results = program(built, harness, edits)
    assert any(wrong or bad for _, _, _, _, wrong, bad in results), results
