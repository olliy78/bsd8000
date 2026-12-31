"""The window, copy and switch routines of the linked kernel on the board model (tests/mch/harness.cpp, plan M3.4):
page and segment borders, odd addresses, length 0, 1 and across pages; unmapped and read only targets give EFAULT and
leave u_nofault clean; a clock interrupt before every instruction of the window routines, of the copy routines and of
resume(), whose handler itself uses the windows and copy()."""
import pytest

import aout
from test_kernel_mch import (Kernel, stub, call, clean, harness, chain, STUB, STUB2, NOP, HALT, RESULT,  # noqa: F401
                             STORE_R2)

pytestmark = pytest.mark.system

USER = 0x41000          # the physical page of the user page at 0; 0x2000 and 0x3000 of user= are pages 1 and 2
MAPS = ["map=101:4303", "map=111:4303", "map=102:4401", "map=112:4401"]     # page 1 writable, page 2 read only
KBUF = 0x9000           # unused data of the kernel, up to 0xAF00
EFAULT, ENOENT = 14, 2
PATTERN = 0x1200        # byte i of the pattern areas is (i + 1) & 0xff
WPAGE = 0x1400          # the click the handler works on (physical 0x50000)

# the clock interrupt uses SEG5, the u window and copy() itself
HANDLER = {"sys/z8001/clock.c": [('#include "kernel.h"\n', '#include "kernel.h"\n#include "../machine/seg.h"\n'),
                                 ("\tcnpoll();\n}", """\tcnpoll();
	{
		mapinfo m;

		savemap(m);
		mapseg5(0x1400, (63 << 8) | RW);
		(*(int *)SEG5)++;
		setwinu(0x5103);
		copy(0x1400, 0x1480, 3);
		clear(0x14c0, 1);
		restormap(m);
	}
}""")]}


@pytest.fixture(scope="module")
def kernel(tmp_path_factory, chain, harness):
    k = Kernel(tmp_path_factory.mktemp("mem"), chain.tools, harness, edits=HANDLER)
    with open(k.path, "rb") as f:
        k.bss = {x.name for x in aout.read(f.read()).symbols if x.type & aout.N_TYPE == aout.N_BSS}
    assert max(v for n, v in k.symbols.items() if n.startswith("_") and v < 0xB000 and n in k.bss) < KBUF, "the buffer of the tests is in the BSS"
    return k


def pattern(n):
    return bytes((i + 1) & 0xFF for i in range(n))


def words(kind, at, data):
    """data as name=address:word settings"""
    return ["%s=%x:%x" % (kind, at + i, data[i] << 8 | data[i + 1]) for i in range(0, len(data), 2)]


def scenario(k, code, extra=(), sweep=False, level=0, fcw=0x5000):
    return k.state(level) + MAPS + stub(code + [NOP, NOP, HALT]) + ["pc=0:%x" % STUB, "fcw=%x" % fcw,
                                                                     "sweep=%d" % sweep] + list(extra)


def called(k, f, *args, **kw):
    """call f(args) and store r2"""
    return scenario(k, call(k[f], *args) + STORE_R2, **kw)


def outs(k, r, extra):
    """the values of the out= and pout= settings after the four of state()"""
    all_values = [int(x, 16) for x in r.line.split('"')[0].split()[8 + 20:]]
    return all_values[4:]


def peek(kind, at, n):
    return ["%s=%x" % (kind, at + i) for i in range(0, n, 2)]


def data_of(values):
    return b"".join(v.to_bytes(2, "big") for v in values)


def phys_of_user(a):
    """the address in user= / pout= of the user address a (pages 0, 1, 2, 15)"""
    return {0: 0x0000, 1: 0x2000, 2: 0x3000, 15: 0x1000}[a >> 12] + (a & 0xFFF)


def split_pout(uaddr, n):
    return ["pout=%x" % (USER + phys_of_user(uaddr + i)) for i in range(0, n, 2)]


def user_words(uaddr, data):
    return ["user=%x:%x" % (phys_of_user(uaddr + i), data[i] << 8 | data[i + 1]) for i in range(0, len(data), 2)]


def test_copyin(kernel):
    """from the pages 0 and 1 and, read only, 2; 3 is not mapped; no wrap at the end of the 64 KB"""
    k = kernel
    cases = [(0x0100, 0, 64, 0), (0x0FE0, 0x10, 64, 0), (0x0101, 0x20, 33, 0), (0x0100, 1, 34, 0), (0x0FFF, 0x31, 2, 0),
             (0x0200, 0, 0, 0), (0x0201, 0, 1, 0), (0x0F00, 0, 0x200, 0), (0x2F00, 0, 0x40, 0),
             (0x2FF0, 0, 0x40, EFAULT), (0x3000, 0, 0x20, EFAULT), (0xFFF0, 0, 0x40, EFAULT)]
    out = {}
    for i, (ua, ko, n, want) in enumerate(cases):
        src = pattern(0x212)
        set_ = user_words(ua & ~1, src[:(n + 3) & ~1]) if want == 0 and n else []
        out["in%d" % i] = called(k, "vcopyin", ua, KBUF + ko, n,
                                 extra=set_ + peek("out", KBUF, 0x240) + ["out=%x" % (k.u + k.off["u_nofault"])])
    for i, (ua, ko) in enumerate([(0x101, KBUF), (0x100, KBUF + 1)]):
        out["odd%d" % i] = called(k, "copyin", ua, ko, 4)
    results = k.run(out)
    assert [results["odd%d" % i].result for i in (0, 1)] == [EFAULT, EFAULT]
    for i, (ua, ko, n, want) in enumerate(cases):
        r = results["in%d" % i]
        assert r.end, r.line
        v = outs(k, r, 0)
        got, nofault = data_of(v[:-1]), v[-1]
        assert (r.result, nofault) == (want, 0), (cases[i], r.line[:300])
        if want == 0:
            expect = bytearray(0x240)
            expect[ko:ko + n] = pattern(0x212)[ua & 1:(ua & 1) + n]
            assert got == bytes(expect), cases[i]


def test_copyout(kernel):
    k = kernel
    cases = [(0x0100, 0, 64, 0), (0x0FE0, 0x10, 64, 0), (0x0101, 0x20, 33, 0), (0x0100, 1, 34, 0), (0x0201, 0, 1, 0),
             (0x0FF0, 0, 0x20, 0),                                  # over a page border
             (0x3000, 0, 2, EFAULT), (0x2FF0, 0, 0x40, EFAULT), (0xFFF0, 0, 0x40, EFAULT)]
    out = {}
    for i, (ua, ko, n, want) in enumerate(cases):
        src = pattern(0x240)
        check = split_pout(ua & ~1, (n + 3) & ~1) if want == 0 else []
        out["out%d" % i] = called(k, "vcopyout", KBUF + ko, ua, n,
                                  extra=words("w", KBUF, src) + ["out=%x" % (k.u + k.off["u_nofault"])] + check)
    # read only: page 2
    out["ro"] = called(k, "copyout", KBUF, 0x3010, 4, extra=words("w", KBUF, pattern(16)) +
                       ["user=3010:0", "out=%x" % (k.u + k.off["u_nofault"]), "pout=%x" % (USER + 0x3010)])
    results = k.run(out)
    for i, (ua, ko, n, want) in enumerate(cases):
        r = results["out%d" % i]
        assert r.end, r.line
        v = outs(k, r, 0)
        assert (r.result, v[0]) == (want, 0), (cases[i], r.line[:300])
        if want == 0:
            got = data_of(v[1:])
            off = ua & 1
            assert got[off:off + n] == pattern(0x240)[ko:ko + n], cases[i]
    r = results["ro"]
    assert r.end and r.result == EFAULT and outs(k, r, 0) == [0, 0], r.line


def test_strings_words_and_bytes(kernel):
    k = kernel
    lenp = KBUF + 0x100
    text = b"hallo, world\0\0"
    scen = {
        "instr": called(k, "copyinstr", 0x0FFA, KBUF, 64, lenp,
                        extra=user_words(0x0FFA, text) + peek("out", KBUF, 14) + ["out=%x" % lenp]),
        "toolong": called(k, "copyinstr", 0x0100, KBUF, 5, lenp, extra=user_words(0x0100, text) + ["out=%x" % lenp]),
        "instrbad": called(k, "copyinstr", 0x3000, KBUF, 20, lenp),
        "outstr": called(k, "copyoutstr", KBUF, 0x0101, 64, lenp,
                         extra=words("w", KBUF, text) + split_pout(0x0100, 16) + ["out=%x" % lenp]),
        "fuword": called(k, "fuword", 0x0100, extra=["user=100:1234"]),
        "fuwordodd": called(k, "fuword", 0x0101),
        "fuwordbad": called(k, "fuword", 0x3000),
        "fubyte": called(k, "fubyte", 0x0101, extra=["user=100:12ab"]),
        "subyte": called(k, "subyte", 0x0101, 0x7E, extra=["user=100:1234", "pout=%x" % (USER + 0x100)]),
        "suword": called(k, "suword", 0x0102, 0xBEEF, extra=["pout=%x" % (USER + 0x102)]),
        "suwordro": called(k, "suword", 0x2000, 1),
    }
    r = k.run(scen)
    for name in scen:
        assert r[name].end, r[name].line
    v = outs(k, r["instr"], 0)
    assert r["instr"].result == 0 and data_of(v[:-1])[:13] == text[:13] and v[-1] == 13, r["instr"].line
    assert r["toolong"].result == ENOENT and outs(k, r["toolong"], 0) == [5], r["toolong"].line
    assert r["instrbad"].result == EFAULT
    v = outs(k, r["outstr"], 0)
    assert r["outstr"].result == 0 and data_of(v[1:])[1:14] == text[:13] and v[0] == 13, r["outstr"].line
    assert (r["fuword"].result, r["fubyte"].result) == (0x1234, 0xAB)
    assert r["fuwordodd"].result == r["fuwordbad"].result == r["suwordro"].result == 0xFFFF
    assert (r["subyte"].result, outs(k, r["subyte"], 0)) == (0, [0x127E])
    assert (r["suword"].result, outs(k, r["suword"], 0)) == (0, [0xBEEF])


def test_the_instruction_space_of_the_user(kernel):
    """copyiin() goes by the words that sureg() keeps in the u page, not by the data side of segment 1"""
    k = kernel
    iword = 0xF400          # MM_UMAPPER: the I page 0 of the user
    scen = {
        "iin": called(k, "copyiin", 0x0010, KBUF, 8, extra=["w=%x:%x" % (iword, 0x5201), at_phys(0x52010, 0x6789),
                                                            "out=%x" % KBUF]),
        "nopage": called(k, "copyiin", 0x0010, KBUF, 8, extra=["w=%x:0" % iword]),
        "iout": called(k, "copyiout", KBUF, 0x0010, 2, extra=["w=%x:%x" % (iword, 0x5203), "w=%x:4321" % KBUF,
                                                             "pout=52010"]),
        "ioutro": called(k, "copyiout", KBUF, 0x0010, 2, extra=["w=%x:%x" % (iword, 0x5201)]),
    }
    r = k.run(scen)
    assert r["iin"].result == 0 and outs(k, r["iin"], 0) == [0x6789] and r["iin"].end, r["iin"].line
    assert r["nopage"].result == EFAULT and r["ioutro"].result == EFAULT
    assert r["iout"].result == 0 and outs(k, r["iout"], 0) == [0x4321], r["iout"].line


def at_phys(a, value):
    """user= sets memory relative to the user page at 0x41000"""
    return "user=%x:%x" % (a - USER, value)


def test_copy_and_clear_of_clicks(kernel):
    """over a page border; the clicks before and behind stay"""
    k = kernel
    src, dst = 0x1500, 0x1600           # physical 0x54000 and 0x58000
    n = 0x48
    marks = [0, 2, 0xFFE, 0x1000, n * 64 - 2]
    set_ = [at_phys(src * 64 + a, 0x1000 + i) for i, a in enumerate(marks)]
    set_ += [at_phys(dst * 64 + a, 0xAAAA) for a in marks + [n * 64]]
    look = ["pout=%x" % (dst * 64 + a) for a in marks + [n * 64]]
    r = k.run({"copy": scenario(k, call(k["copy"], src, dst, n), extra=set_ + look),
               "clear": scenario(k, call(k["clear"], dst, n), extra=set_ + look),
               "none": scenario(k, call(k["copy"], src, dst, 0) + call(k["clear"], dst, 0), extra=set_ + look)})
    assert outs(k, r["copy"], 0) == [0x1000, 0x1001, 0x1002, 0x1003, 0x1004, 0xAAAA], r["copy"].line
    assert outs(k, r["clear"], 0) == [0, 0, 0, 0, 0, 0xAAAA], r["clear"].line
    assert outs(k, r["none"], 0) == [0xAAAA] * 6, r["none"].line


def sweeps(k):
    """each with an interrupt before every instruction"""
    user = user_words(0x0FF0, pattern(32))
    u = k.u
    return {
        "copyin": called(k, "copyin", 0x0FF0, KBUF, 32, extra=user + peek("out", KBUF, 32), sweep=True),
        "copyout": called(k, "copyout", KBUF, 0x0FF0, 32,
                          extra=words("w", KBUF, pattern(32)) + split_pout(0x0FF0, 32), sweep=True),
        "efault": called(k, "copyin", 0x3000, KBUF, 8, extra=["out=%x" % (u + k.off["u_nofault"])], sweep=True),
        "iin": called(k, "copyiin", 0x0010, KBUF, 8, extra=["w=f400:5201", "out=%x" % KBUF], sweep=True),
        "instr": called(k, "copyinstr", 0x0100, KBUF, 16, 0, extra=user_words(0x0100, b"abcdefg\0") +
                        peek("out", KBUF, 8), sweep=True),
        "copy": scenario(k, call(k["copy"], 0x1500, 0x1600, 3), sweep=True,
                         extra=[at_phys(0x54000 + 2 * i, 0x2000 + i) for i in range(96)] +
                         [at_phys(0x58000 + 2 * i, 0) for i in range(96)] +
                         ["pout=%x" % (0x58000 + 2 * i) for i in range(0, 96, 5)]),
        "clear": scenario(k, call(k["clear"], 0x1500, 3), sweep=True,
                          extra=[at_phys(0x54000 + 2 * i, 0x2000 + i) for i in range(96)] +
                          ["pout=%x" % (0x54000 + 2 * i) for i in range(0, 96, 5)]),
        # SEG5 shows one page, then another, then nothing; its words are read back
        "window": scenario(k, call(k["mapseg5f"], 0x1500, 0x3F06) + [0x2105, 0x1111, 0x6F05, 0xB000] +
                           call(k["mapseg5f"], 0x1540, 0x3F06) + [0x2105, 0x2222, 0x6F05, 0xB000] +
                           call(k["mapseg5f"], 0x1500, 0x3F06) + [0x6102, 0xB000] + STORE_R2 +
                           call(k["mapseg5f"], 0, 0), extra=["pout=54000", "pout=55000"], sweep=True),
    }


def check_sweeps(results):
    for name, r in results.items():
        clean(r)


def test_an_interrupt_at_each_instruction_of_copying_and_windows(kernel):
    r = kernel.run(sweeps(kernel))
    check_sweeps(r)
    assert outs(kernel, r["window"], 0) == [0x1111, 0x2222] and r["window"].result == 0x1111, r["window"].line
    assert r["efault"].result == EFAULT and outs(kernel, r["efault"], 0) == [0]


NEW = 0x1700            # the click of the other u page (physical 0x5c000)


MARKS = 16              # words that are on the stack when setjmp() saves it


def switch(k):
    """setjmp() deep in the stack, copy the u page, return from there, resume() on the copy from high up: the
    registers and the stack are those of setjmp().  An interrupt that used the stack of the new page before r15 is
    restored would destroy the words that were pushed."""
    label = KBUF
    upage = 0x40000 >> 6
    body = []
    for i in range(MARKS):
        body += [0x0DF9, 0x5A00 + i]                    # push @r15,#n
    body += call(k["setjmp"], label)
    # test r2; jr nz,done; copy the u page; inc r15; longjmp(NEW, label)
    tail = call(k["copy"], upage, NEW, 64) + [0xA9FF, 0xA9FF] + call(k["longjmp"], NEW, label)
    body += [0x8D24, 0xEE00 | len(tail)] + tail
    # done: r2 (1) to RESULT, a word through F000
    body += STORE_R2 + [0x2105, 0xBEEF, 0x6F05, 0xF800]
    marks = ["pout=%x" % (NEW * 64 + 0xFFE - 2 * (i + 1)) for i in range(MARKS)]
    return scenario(k, body, extra=["out=%x" % k["upclick"], "pout=%x" % (NEW * 64 + 0x800), "pout=40800"] + marks,
                    sweep=True)


def test_resume_with_an_interrupt_at_each_instruction(kernel):
    r = kernel.run({"switch": switch(kernel)})["switch"]
    clean(r)
    assert r.result == 1 and r.rr15 == 0xFFFE - 2 * MARKS, r.line
    assert outs(kernel, r, 0) == [NEW, 0xBEEF, 0] + [0x5A00 + i for i in range(MARKS)], r.line


# counter-checks

def broken(tmp_path_factory, chain, harness, name, edits):
    all_edits = dict(HANDLER)
    all_edits.update(edits)
    return Kernel(tmp_path_factory.mktemp(name), chain.tools, harness, edits=all_edits)


def test_counter_copy_with_interrupts_on(tmp_path_factory, chain, harness):
    """pcopy() without di: the handler's copy() takes the windows away in the middle"""
    k = broken(tmp_path_factory, chain, harness, "nodi", {"sys/z8001/mch_map.s": [
        ("_pcopy:\n\tldctl\tr0,fcw\n\tdi\tvi\n", "_pcopy:\n\tldctl\tr0,fcw\n\tnop\n")]})
    r = k.run({"copy": sweeps(k)["copy"]})["copy"]
    assert r.end and r.wrong > 0, r.line


def test_counter_nofault_is_left(tmp_path_factory, chain, harness):
    k = broken(tmp_path_factory, chain, harness, "nofault", {"sys/z8001/mch_map.s": [
        ("umout:\n\tldctl\tfcw,r0\n\tpop\tr0,@r15\n\tld\t_u+U_NOFAULT,r0\n",
         "umout:\n\tldctl\tfcw,r0\n\tpop\tr0,@r15\n")]})
    r = k.run({"efault": sweeps(k)["efault"]})["efault"]
    assert r.end and outs(k, r, 0) != [0], r.line


def test_counter_switch_with_interrupts_on(tmp_path_factory, chain, harness):
    k = broken(tmp_path_factory, chain, harness, "resume", {"sys/z8001/mch_map.s": [
        ("\tld\tr1,%4(r15)\n\tdi\tvi\n", "\tld\tr1,%4(r15)\n\tnop\n")]})
    r = k.run({"switch": switch(k)})["switch"]
    assert r.wrong > 0, r.line
