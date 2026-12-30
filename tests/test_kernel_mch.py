"""The linked kernel on the board model (tests/mch/harness.cpp, plan M3.3): a vectored interrupt before every
instruction of the level routines, of trap entry and exit, of the system call path and of printf; segment trap with
and without u_nofault; every trap of a user program and its signal; the depth of the return stack."""
import glob
import os
import subprocess

import pytest

import aout
import env
import kbuild
import kcalls
import tc

pytestmark = pytest.mark.system
HARNESS = os.path.join(env.ROOT, "tests", "mch", "harness.cpp")

STUB, STUB2 = 0x8E00, 0x8E40            # unused bytes behind the base text
FMT, RESULT, PROC, KSTACK, KRET = 0xAF80, 0xAF90, 0xAF00, 0xF590, 0xF490
SIGILL, SIGSEGV = 4, 11

PROBE = """\
#undef KERNEL
#include "param.h"
#include "../machine/seg.h"
#include "user.h"
#include "proc.h"
#include <stdio.h>
main()
{
	struct user *up = 0;
	struct proc *p = 0;

	printf("u_procp %u\\n", &up->u_procp);
	printf("u_kovsp %u\\n", &up->u_kovsp);
	printf("u_nofault %u\\n", &up->u_nofault);
	printf("u_rlimit %u\\n", &up->u_rlimit);
	printf("p_pid %u\\n", &p->p_pid);
	printf("p_sig %u\\n", &p->p_sig);
	printf("p_stat %u\\n", &p->p_stat);
	printf("p_sigmask %u\\n", &p->p_sigmask);
	exit(0);
}
"""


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
    r = subprocess.run(["g++", "-std=c++20", "-O2", "-I" + emu] + sources + ["-o", out], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-4000:]
    return out


@pytest.fixture(scope="module")
def chain(tmp_path_factory):
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2)


class Kernel:
    """a built kernel: its symbols and the offsets the scenarios need"""

    def __init__(self, directory, tools, harness, edits=None):
        self.directory, self.harness = str(directory), harness
        self.builder, _, _ = kbuild.build(self.directory, tools, edits=edits)
        self.path = os.path.join(self.directory, "unix")
        with open(self.path, "rb") as f:
            o = aout.read(f.read())
        self.symbols = {s.name: s.value for s in o.symbols}             # static variables too
        self.symbols.update({s.name: s.value for s in o.symbols if s.type & aout.N_EXT})
        assert not any(o.text[STUB:STUB2 + 64]), "the place of the stubs is in use"
        with open(os.path.join(self.builder.build, "probe.c"), "w") as f:
            f.write(PROBE)
        program = self.builder.program("probe.c", "probe", True)
        status, text = tc.run_guest(program, [], self.builder.build, abi="bsd")
        assert status == 0, text
        self.off = {name: int(v) for name, v in (line.split() for line in text.splitlines())}
        self.u = self.symbols["_u"]

    def __getitem__(self, name):
        return self.symbols["_" + name]

    def run(self, scenarios):
        """scenarios: {name: [words]} -> {name: Result}"""
        path = os.path.join(self.directory, "scenarios.%s" % next(iter(scenarios)))
        with open(path, "w") as f:
            for name, words in scenarios.items():
                f.write("name=%s %s\n" % (name, " ".join(words)))
        r = subprocess.run([self.harness, self.path, path], capture_output=True, text=True, timeout=1200)
        assert r.returncode == 0, (r.returncode, r.stderr)
        return {line.split()[0]: Result(line) for line in r.stdout.splitlines()}

    def state(self, level=0):
        """the data every scenario starts with: a process, the stack pattern, the level"""
        p = self.off
        words = [(self.u + p["u_procp"], PROC), (self.u + p["u_kovsp"], KRET), (PROC + p["p_pid"], 5),
                 (PROC + p["p_stat"], 3 << 8), (PROC + p["p_sigmask"], 0xFFFF), (PROC + p["p_sigmask"] + 2, 0xFFFF),
                 (self["cpulvl"], level), (self["clockon"], 1),
                 (self.u + p["u_rlimit"], 0x7FFF)]         # no CPU limit: a tick must not send SIGXCPU
        words += [(KSTACK + 2 * i, 0xA5A5) for i in range(4)]
        return ["w=%x:%x" % w for w in words] + [
            "irq=%x" % self["clkintr"], "level=%x" % self["cpulvl"], "r=f:fffe",
            "out=%x" % (PROC + p["p_sig"]), "out=%x" % (PROC + p["p_sig"] + 2), "out=%x" % (self.u + p["u_kovsp"]),
            "out=%x" % RESULT]


class Result:
    def __init__(self, line):
        head, console, _ = line.split('"')
        f = head.split()
        self.end, self.instructions, self.runs, self.wrong, self.lost, self.nested, self.maxret = map(int, f[1:8])
        v = [int(x, 16) for x in f[8:]]
        self.r, self.r14, self.r15, self.rr15, self.pc, self.seg, self.fcw = v[:14], v[14], v[15], v[16], v[17], v[18], v[19]
        self.sig = v[20] << 16 | v[21]
        self.kovsp, self.result = v[22], v[23]
        self.console = console
        self.line = line


def clean(r, taken=True):
    assert r.end, r.line
    assert (r.wrong, r.nested) == (0, 0), r.line
    if taken:
        assert r.lost == 0 and r.runs >= r.instructions - 1, r.line


def stub(words, at=STUB):
    return ["text=%x:%x" % (at + 2 * i, w) for i, w in enumerate(words)]


def call(f, *args):
    out = []
    for a in reversed(args):
        out += [0x0DF9, a]                              # push @r15,#a
    out += [0x5F00, f]                                  # call f
    if args:
        out += [0xA9F0 | (2 * len(args) - 1)]           # inc r15,#n
    return out


NOP, HALT, PUSH_R2 = 0x8D07, 0x7A00, 0x93F2
STORE_R2 = [0x6F02, RESULT]                             # ld RESULT,r2

LEVELS = [("_splnet", 2), ("_splsoftclock", 1), ("splbio", 5), ("spltty", 5), ("splclock", 6), ("splhigh", 7),
          ("_splhigh", 7), ("_spl0", 0)]


def level_scenarios(k):
    """spl*(), then splx() of its result, from level 0 and from level 7 (which ends with _spl0)"""
    out = {}
    for name, level in LEVELS:
        for old in (0, 7):
            code = call(k[name]) + STORE_R2 + [PUSH_R2, 0x5F00, k["splx"], 0xA9F1]
            if old:
                code += call(k["_spl0"])
            code += [NOP, NOP, HALT]
            out["%s.%d" % (name, old)] = k.state(old) + stub(code) + [
                "pc=0:%x" % STUB, "fcw=%x" % (0x4000 if old else 0x5000), "sweep=1"]
    for new in (0, 7):
        code = call(k["splx"], new) + STORE_R2 + call(k["_spl0"]) + [NOP, NOP, HALT]
        out["splx.%d" % new] = k.state(0) + stub(code) + ["pc=0:%x" % STUB, "fcw=5000", "sweep=1"]
    return out


# trap() and hardclock() save and restore the mapping of the kernel window as PL500 does: functions of work
# package M3.4
NOMAP = [('savemap() { panic("savemap"); }', "savemap() {}"), ('restormap() { panic("restormap"); }', "restormap() {}")]


@pytest.fixture(scope="module")
def kernel(tmp_path_factory, chain, harness):
    return Kernel(tmp_path_factory.mktemp("mch"), chain.tools, harness)


@pytest.fixture(scope="module")
def nomap(tmp_path_factory, chain, harness):
    return Kernel(tmp_path_factory.mktemp("nomap"), chain.tools, harness, edits={"sys/z8001/stubs.c": NOMAP})


def bound(k):
    """the depth of the return stack that kcalls.py computes: a chain plus one interrupt"""
    graph = kcalls.Graph(k.builder.build)
    region = kcalls.regions(k.builder.kernel)
    return sum(graph.depth(region, roots)[0] for roots in (kcalls.ROOTS, kcalls.INTERRUPTS))


def test_an_interrupt_at_each_instruction_of_spl_and_splx(nomap):
    out = nomap.run(level_scenarios(nomap))
    for name, level in LEVELS:
        for old in (0, 7):
            r = out["%s.%d" % (name, old)]
            clean(r)
            assert r.result == old, "%s returns the old level: %s" % (name, r.line)
    for new in (0, 7):
        clean(out["splx.%d" % new])
        assert out["splx.%d" % new].result == 0


def user(k, code, sweep=False):
    code = code + [NOP, NOP, NOP]
    return k.state(0) + ["user=%x:%x" % (2 * i, w) for i, w in enumerate(code)] + [
        "pc=1:0", "fcw=1800", "stop=1:%x" % (2 * len(code)), "r=e:2222", "sweep=%d" % sweep]


def test_system_call_with_an_interrupt_at_each_instruction(nomap):
    """sc #20 (getpid) of a user program: trap entry, syscall(), the way out"""
    r = nomap.run({"getpid": user(nomap, [0x7F14], sweep=True)})["getpid"]
    clean(r)
    assert (r.r[2], r.seg, r.sig) == (5, 1, 0), r.line
    assert r.r[4:14] == [0x1100 + i for i in range(4, 14)] and r.r[0:2] == [0x1100, 0x1101], r.line
    assert (r.r14, r.r15, r.rr15, r.kovsp) == (0x2222, 0xFF00, 0xFFFE, KRET), r.line
    assert 0 < r.maxret <= bound(nomap), (r.maxret, bound(nomap))
    print("return stack: %d entries, computed bound %d" % (r.maxret, bound(nomap)))


def test_printf_with_an_interrupt_at_each_instruction(nomap):
    scenario = nomap.state(0) + ["b=%x:%x" % (FMT + i, c) for i, c in enumerate(b"x=%d\n\0")] + stub(
        call(nomap["printf"], FMT, 7) + [NOP, NOP, HALT]) + ["pc=0:%x" % STUB, "fcw=5000", "sweep=1"]
    r = nomap.run({"printf": scenario})["printf"]
    clean(r)
    assert r.console == "x=7\\n\\r", r.line
    assert r.kovsp == KRET and 0 < r.maxret <= bound(nomap), r.line


# every clock message wants the processor; the switch itself (M3.4) only clears the wish
SWITCH = {"sys/z8001/stubs.c": NOMAP,
          "sys/z8001/clock.c": [("\tcnpoll();\n}", "\tcnpoll();\n\t{ extern int runrun; runrun = 1; }\n}")],
          "sys/z8001/trap.c": [("setrq(u.u_procp);", ";"), ("swtch();\n\t}\n\tif (u.u_prof", "runrun = 0;\n\t}\n\tif (u.u_prof")]}


def wish_left(k):
    s = user(k, [0x7F14], sweep=True) + ["out=%x" % k["runrun"]]
    return k.run({"getpid": s})["getpid"]


def test_no_wish_for_the_processor_is_left(tmp_path_factory, chain, harness):
    """an interrupt at any instruction of a system call: the program does not go on while runrun is set"""
    clean(wish_left(Kernel(tmp_path_factory.mktemp("switch"), chain.tools, harness, edits=SWITCH)))


def test_counter_no_second_look_at_runrun(tmp_path_factory, chain, harness):
    edits = dict(SWITCH, **{"sys/z8001/trap.c": SWITCH["sys/z8001/trap.c"] + [
        ("while (_splhigh(), runrun) {", "while (_splhigh(), 0) {")]})
    r = wish_left(Kernel(tmp_path_factory.mktemp("nolook"), chain.tools, harness, edits=edits))
    assert r.end and r.wrong > 0, r.line


TRAPS = {"privileged": ([HALT], SIGILL), "epu": ([0x8E00, 0x0000], SIGILL), "unmapped": ([0x6100, 0x2000], SIGSEGV)}


def test_each_trap_of_a_user_program(nomap):
    """the signal of design.md, registers kept, one clock interrupt at any instruction"""
    out = nomap.run({name: user(nomap, code, sweep=True) for name, (code, _) in TRAPS.items()})
    for name, (_, signal) in TRAPS.items():
        r = out[name]
        clean(r)
        assert r.sig == 1 << (signal - 1), (name, r.line)
        assert (r.seg, r.r14) == (1, 0x2222) and r.r[1:14] == [0x1100 + i for i in range(1, 14)], (name, r.line)


def test_segment_trap_of_the_kernel(kernel):
    """with u_nofault the program goes on there, without it: panic("trap")"""
    load = [0x6100, 0xD800, HALT]                       # ld r0,%D800: an invalid page
    nofault = kernel.state(0) + stub(load) + stub([0x2101, 1, HALT], STUB2) + [
        "w=%x:%x" % (kernel.u + kernel.off["u_nofault"], STUB2), "pc=0:%x" % STUB, "fcw=5000"]
    fatal = kernel.state(0) + stub(load) + ["pc=0:%x" % STUB, "fcw=5000", "stop=0:%x" % kernel["panic"]]
    out = kernel.run({"nofault": nofault, "fatal": fatal})
    r = out["nofault"]
    assert r.end and r.r[1] == 1 and r.pc == STUB2 + 6 and r.rr15 == 0xFFFE, r.line
    r = out["fatal"]
    assert r.end and r.pc == kernel["panic"] and "seg trap" not in r.console, r.line


# counter-checks: broken level routines and a broken trap exit

def test_counter_spl_that_enables_the_interrupt_before_the_level(tmp_path_factory, chain, harness):
    """splx() to level 7 with VIE left on: the handler runs above level 0"""
    k = Kernel(tmp_path_factory.mktemp("spl"), chain.tools, harness, edits={"sys/z8001/mch_xxx.s": [
        ("__splhigh:\n\tdi\tvi\n", "__splhigh:\n\tei\tvi\n")]})
    out = k.run({n: s for n, s in level_scenarios(k).items() if n.startswith("_splhigh.")})
    assert any(r.nested for r in out.values()), [r.line for r in out.values()]


def test_counter_trap_exit_that_loses_a_register(tmp_path_factory, chain, harness):
    k = Kernel(tmp_path_factory.mktemp("exit"), chain.tools, harness, edits={"sys/z8001/mch_trap.s": [
        ("ldm\tr0,@r15,#15", "ldm\tr0,@r15,#4")]})
    r = k.run({"getpid": user(k, [0x7F14])})["getpid"]
    assert r.end and r.r[4:14] != [0x1100 + i for i in range(4, 14)], "r4 to r13 are not restored: " + r.line
