"""The kernel runs on the emulated A5120.16 with the EM1024 and its mapper (plan M3.3): boot program, start code,
the version line of PL500 and, after startup() of M3.4, without a usable root (the boot device of a preloaded kernel is 0, a floppy without swap) the panic of PL500; the clock
and the console with variants of the kernel built through the `edits` of kbuild.  Each run takes 8 to 30 seconds."""
import os
import re
import struct

import pytest

import aout
import env
import kboot
import kbuild
import tc

pytestmark = pytest.mark.system

VERSION = "2.11 BSD UNIX (BSD 8000): BSD8000"
CYCLES_PER_TICK = 49152         # 2.4576 MHz machine clock, 50 Hz
TICKS = int(os.environ.get("BSD8000_TICKS", 2000))
# main() finds no swap partition on the floppy of unit 0 and panics before it prints the memory lines (they follow the
# mount of the root): the memory size is read from physmem in memory
PANIC_LINES = ("panic: swsiz", "halting")
START = 'gscreen "halting" 200000000'


@pytest.fixture(scope="module")
def tools(c1tools, tmp_path_factory):
    """stage 2 of the tool chain (through the cache)"""
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2).tools


def build(tmp_path_factory, tools, name, edits=None):
    d = tmp_path_factory.mktemp(name)
    b, _, _ = kbuild.build(str(d), tools, edits=edits)
    return d / "boot", d / "unix", b


@pytest.fixture(scope="module")
def kernel(tmp_path_factory, tools):
    return build(tmp_path_factory, tools, "kernel")


def start(tmp_path, kernel, after=(START, "screen"), **kw):
    log = kboot.Run(tmp_path, kernel[0], kernel[1]).run(list(after), **kw)
    return log, kboot.screen(log)


def save_physmem(kernel, path):
    """-> the debugger command that writes physmem of the running kernel (data: physical 0 on) to a file"""
    return "save %s em:%X 2" % (path, symbol(kernel[1], "_physmem"))


def clicks(path):
    with open(path, "rb") as f:
        return struct.unpack(">H", f.read())[0]


def symbol(unix, name):
    for s in aout.read(open(unix, "rb").read()).symbols:
        if s.name == name:
            return s.value
    raise KeyError(name)


def started(screen, physmem, mem=1048576):
    assert VERSION in screen
    assert physmem * 64 == mem, "startup() found %d bytes of memory" % (physmem * 64)
    for line in PANIC_LINES:
        assert line in screen
    assert re.search(r"r0 [0-9A-F]+ r1 .* r7 [0-9A-F]+\s*\n\s*r8 .* r15 [0-9A-F]+", screen), "no register dump"


def test_start(tmp_path, kernel):
    _, screen = start(tmp_path, kernel, after=(START, "screen", save_physmem(kernel, tmp_path / "physmem")))
    started(screen, clicks(tmp_path / "physmem"))


@pytest.mark.parametrize("random_seed", [1, 4711, 123456])
def test_start_with_random_memory_and_mapper(tmp_path, kernel, random_seed):
    _, screen = start(tmp_path, kernel, options=["--em-zufall", str(random_seed)],
                      after=(START, "screen", save_physmem(kernel, tmp_path / "physmem")))
    started(screen, clicks(tmp_path / "physmem"))


def test_warm_start(tmp_path, kernel):
    """reset of the machine after a run: memory and mapper keep what the first kernel left"""
    run = kboot.Run(tmp_path, kernel[0], kernel[1])
    again = ([START, "screen", save_physmem(kernel, tmp_path / "first"), "reset", 'gscreen "A>" 300000000', "screen"]
             + run.start() + [START, "screen", save_physmem(kernel, tmp_path / "second")])
    log = run.run(again)
    screens = ["\n".join(x) for x in kboot.screens(log)]      # the waits of the script show screens too
    first = next(i for i, x in enumerate(screens) if "halting" in x)
    empty = next(i for i, x in enumerate(screens) if i > first and "halting" not in x)
    assert empty < len(screens) - 1, "no second run"
    started(screens[first], clicks(tmp_path / "first"))
    started(screens[-1], clicks(tmp_path / "second"))


def test_start_with_4_mb(tmp_path, kernel):
    _, screen = start(tmp_path, kernel, em="em1024+mapper+4m",
                      after=(START, "screen", save_physmem(kernel, tmp_path / "physmem")))
    started(screen, clicks(tmp_path / "physmem"), mem=65472 * 64)


def test_the_memory_disk_of_the_tests_is_not_delivered(kernel):
    """tests/data/kernel/md.c goes into variants of the kernel only: the delivered one has z8001/md.c"""
    with open(kernel[1], "rb") as f:
        unix = f.read()
    assert b"mdroot\0" in unix and b"md: bad transfer" not in unix


def test_counter_no_mapper(tmp_path, kernel):
    _, screen = start(tmp_path, kernel, after=("g 30000000", "screen"), em="em1024")
    assert "BSD 8000: no mapper, halted" in screen
    assert VERSION not in screen


def test_counter_no_kernel_in_memory(tmp_path, kernel):
    """nothing in memory: the boot program reads the root disk, here a MUTOS floppy without a 2.11BSD file system"""
    _, screen = start(tmp_path, kernel, after=("g 30000000", "screen"), load=False)
    assert "BSD 8000: no file system on the root disk, halted" in screen
    assert VERSION not in screen


def test_panic_on_purpose(tmp_path_factory, tmp_path, tools):
    k = build(tmp_path_factory, tools, "onpurpose",
              {"sys/z8001/machdep2.c": [("saveseg5(seg5);", 'panic("on purpose");')]})
    _, screen = start(tmp_path, k)
    assert "panic: on purpose" in screen and "halting" in screen
    assert "panic: swsiz" not in screen


# variants that reach the idle loop from the start of startup(): the clock counts
COUNT = [("static int clockon;", "static int clockon;\nlong nticks;"),
         ("while (clockon && n-- > 0)", "while (clockon && n-- > 0 && ++nticks)")]
def loop(body):
    return {"sys/z8001/machdep2.c": [("saveseg5(seg5);", "{ extern int noproc; register int s; noproc = 1; "
                                      "clkstart(); (void) _spl0(); for (;;) { %s } }" % body)],
            "sys/z8001/clock.c": COUNT}


STEPS = 60              # ticks: longer than the time level 7 is held


def rate(tmp_path, k):
    """-> (ticks counted, ticks the machine time holds) over 40 seconds of machine time.  With level 7 held the counter
    moves once per hold period, by all the ticks of it (51); so both ends of the window are taken where the counter has
    just moved, found in steps of one tick."""
    address = symbol(k[1], "_nticks")
    steps = ["g %d" % CYCLES_PER_TICK, "d em:%X 4" % address] * STEPS
    after = ["g 60000000", "d em:%X 4" % address] + steps + ["g %d" % ((TICKS - STEPS) * CYCLES_PER_TICK),
                                                             "d em:%X 4" % address] + steps
    log = kboot.Run(tmp_path, k[0], k[1]).run(after, timeout=900)
    found = re.findall(r"c-cyc=(\d+)|em:%05X +(\w\w) (\w\w) (\w\w) (\w\w)" % address, log)
    samples, cycle = [], 0
    for m in found:
        if m[0]:
            cycle = int(m[0])
        else:
            samples.append((int("".join(m[1:]), 16), cycle))
    assert len(samples) == 2 * (STEPS + 1), log[-2000:]

    def edge(part):
        """the first sample after a move from which the counter goes on by at most its own tick: hardclock() runs once a tick, the catching up
        of 51 ticks takes a few ticks itself"""
        i = next(i for i in range(1, len(part)) if part[i][0] != part[i - 1][0])
        return next(a for a, b in zip(part[i:], part[i + 1:]) if b[0] - a[0] <= 1)

    first, last = edge(samples[:STEPS + 1]), edge(samples[STEPS + 1:])
    return last[0] - first[0], (last[1] - first[1]) / CYCLES_PER_TICK


def test_clock_rate(tmp_path_factory, tmp_path, tools):
    k = build(tmp_path_factory, tools, "clock", loop("idle();"))
    counted, expected = rate(tmp_path, k)
    print("clock: %d ticks in %.1f tick times" % (counted, expected))
    assert abs(counted - expected) <= 0.01 * expected


def test_clock_loses_no_tick_at_level_7(tmp_path_factory, tmp_path, tools):
    """level 7 is held for more than one tick again and again"""
    k = build(tmp_path_factory, tools, "clock7", loop("s = splhigh(); delay(400000L); (void) splx(s); idle();"))
    counted, expected = rate(tmp_path, k)
    print("clock at level 7: %d ticks in %.1f tick times" % (counted, expected))
    assert abs(counted - expected) <= 0.01 * expected + 1


def test_counter_clock_with_one_tick_per_message(tmp_path_factory, tmp_path, tools):
    """a clock that counts each message as one tick loses ticks at level 7"""
    edits = loop("s = splhigh(); delay(400000L); (void) splx(s); idle();")
    edits["sys/z8001/clock.c"] = COUNT + [("while (clockon && n-- > 0 && ++nticks)",
                                           "if (clockon && ++nticks)")]
    k = build(tmp_path_factory, tools, "clock1", edits)
    counted, expected = rate(tmp_path, k)
    assert expected - counted > 0.05 * expected


def test_console_echo(tmp_path_factory, tmp_path, tools):
    k = build(tmp_path_factory, tools, "echo", {
        "sys/z8001/cons.c": [("(*linesw[tp->t_line].l_rint)(c, tp);", "cnputc(c);")],
        "sys/z8001/machdep2.c": [("saveseg5(seg5);", 'printf("echo> "); (void) _spl0(); for (;;) idle();')]})
    run = kboot.Run(tmp_path, k[0], k[1])
    after = ['gscreen "echo>" 200000000', "keys bsd8000\\sz8001", "g 20000000", "screen"]
    log = run.run(after)
    assert "echo> bsd8000 z8001" in kboot.screen(log), log[-3000:]


def test_program_status_area_and_icode(kernel):
    """the PSA at 0 of the text, the fixed area at 0 of the data and the program of process 1"""
    o = aout.read(open(kernel[1], "rb").read())
    u = lambda n: struct.unpack_from(">H", o.text, n)[0]
    value = lambda name: symbol(kernel[1], name)
    assert (u(2), u(4), u(6)) == (0x4000, 0, value("_start"))
    for offset, name in ((8, "_tepu"), (0x10, "_tpriv"), (0x18, "_tsc"), (0x20, "_tsegt"), (0x28, "_tnmi"),
                         (0x30, "_tnvi")):
        assert (u(offset + 2), u(offset + 4), u(offset + 6)) == (0x4000, 0, value(name)), name
    assert u(0x3A) == 0x4000
    assert all((u(0x3C + 4 * n), u(0x3E + 4 * n)) == (0, value("_tvi")) for n in range(128))
    assert value("_u") == 0xF000
    # icode: the pushes, the system calls, the strings and the argument list, relative to its own start
    at = value("_icode")
    code = o.data[at:at + struct.unpack_from(">H", o.data, value("_szicode"))[0]]
    w = struct.unpack(">%dH" % (len(code) // 2), code)
    assert w[0] == w[2] == 0x0DF9 and w[4:7] == (0xABF1, 0x7F0B, 0x7F01)
    path, argv = w[3], w[1]
    assert code[path:path + 10] == b"/etc/init\0"
    words = struct.unpack(">3H", code[argv:argv + 6])
    assert code[words[0]:words[0] + 5] == b"init\0" and code[words[1]:words[1] + 6] == b"00000\0" and words[2] == 0
