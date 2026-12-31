"""Times and stack depths of the kernel on the emulated machine (plan M3.4), printed (pytest -s) and held against
wide bounds: fork, exec, process switch, system call, sc #255, putc() and getc() of a character, and the deepest
kernel stack and return stack of a run."""
import re

import pytest

import aout
import bsdutil
import kmem
from kmemfix import DATA, Built

pytestmark = pytest.mark.system

HZ = 2457600.0                  # the clock of the machine in c-cyc of the debugger

# the stack is filled when startup() begins; the end of each trap notes how far down it has been written
STACK = {
    "sys/z8001/machdep2.c": [("saveseg5(seg5);", """saveseg5(seg5);
	{
		register u_short *q;
		int here;

		for (q = (u_short *)MM_KSTACK; q < (u_short *)&here - 64; q++)
			*q = 0xA5A5;
	}""")],
    "sys/z8001/trap.c": [("stkcheck()\n{\n", """u_short stklow = 0xff00, krethi;

stkcheck()
{
	{
		register u_short *q;

		for (q = (u_short *)MM_KSTACK; *q == 0xA5A5; q++)
			;
		if ((u_short)q < stklow)
			stklow = (u_short)q;
		for (q = (u_short *)MM_KSTACK - 1; (u_short)q >= MM_KRETSTACK && *q == 0; q--)
			;
		if ((u_short)q > krethi)
			krethi = (u_short)q;
	}
""")],
}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("kmeas"))


def files(built):
    lib = built.lib
    switch = lib.objects({"sw.s": bsdutil.HEAD % "ovsw" + bsdutil.function(
        "_ovsw", ["ld\tr0,%2(SP)", "sc\t#%FF", "ld\tr2,r0", "ret"]) + "end ovsw_\n"}, where="sw")["sw.s"]
    bench = list(lib.objects([DATA + "/bench.c"], where="b", includes=[DATA]).values())
    ov = lib.objects({"o1.c": "ov1() { return 1; }\n", "o2.c": "ov2() { return 2; }\n"}, where="o")
    import tc
    program = tc.link(bench + [switch, "-Z", ov["o1.c"], "-Z", ov["o2.c"], "-Y"], built.dir + "/lib/bench",
                      lib.tools, separate=True).path
    return {"/etc/init": lib.program("init", [DATA + "/init.c"]), "/bin/bench": program}


def test_times(built):
    r = kmem.run(built.dir + "/times", built.kernel, files(built), [("bench", [])], timeout=600)
    assert r.file("/out/status") == "bench 0000\n", r.screen
    t = {n: int(v) for n, v in (line.split() for line in r.file("/out/bench").splitlines())}
    switch = (t["pingpong"] - 2 * t["pipe"]) // 2
    result = {"system call": t["syscall"] - t["call"], "sc #255": t["overlay"] - t["call"], "fork+exit+wait": t["fork"],
              "vfork+exit+wait": t["vfork"], "exec": t["vforkexec"] - t["vfork"], "process switch": switch}
    print("\n" + "".join("%s: %d us\n" % x for x in result.items()))
    assert 0 < result["sc #255"] < result["system call"], result
    assert result["system call"] < 2000 and 0 < switch < 20000 and result["fork+exit+wait"] < 100000, result


def test_stack_depth(built):
    k = kmem.kernel(built.dir + "/stk", built.tools, extra=STACK)
    with open(k[1], "rb") as f:
        symbols = {s.name: s.value for s in aout.read(f.read()).symbols}
    program = dict(files(built))
    for n in ("proc", "efault", "exec", "mem"):
        program["/bin/" + n] = built.lib.program(n, [DATA + "/%s.c" % n], includes=[DATA])
    program["/bin/args411"] = built.lib.program("args", [DATA + "/args.c"], includes=[DATA])
    r = kmem.run(built.dir + "/depth", k, program, [(n, []) for n in ("proc", "efault", "exec", "mem", "bench")],
                 timeout=900, after=['gscreen "init: done" 3000000000', "screen",
                                     "d em:%X 2" % symbols["_stklow"], "d em:%X 2" % symbols["_krethi"]])
    values = [int(a + b, 16) for a, b in re.findall(r"em:[0-9A-F]+ +(\w\w) (\w\w)", r.log)]
    assert len(values) >= 2, r.log[-3000:]
    free = values[-2] - 0xF590
    entries = (values[-1] - 0xF490) // 4 + 1
    print("\nkernel stack: %d of %d bytes used, %d free; return stack: %d of 64 entries" %
          (0x10000 - values[-2], 0x10000 - 0xF590, free, entries))
    assert free >= 256, "design.md section 5: a second page would be needed"
    assert 0 < entries < 64


# a loop of 1000 putc() and getc() on a clist in startup(), between two marks; an empty loop before it
CLIST = {"sys/z8001/machdep2.c": [('#include "clist.h"\n', '#include "clist.h"\n#include "ioctl.h"\n#include "tty.h"\n'), ("(void) initdisklabels();", """{
		static struct clist q;
		register int k;

		mark1();
		for (k = 0; k < 1000; k++)
			;
		mark2();
		for (k = 0; k < 1000; k++) {
			(void) putc('x', &q);
			(void) getc(&q);
		}
		mark3();
	}
	(void) initdisklabels();"""),
    ("initdisklabels()\n{", "mark1() {}\nmark2() {}\nmark3() {}\n\ninitdisklabels()\n{")]}


def test_putc_and_getc(built):
    """the time of one putc() and one getc() of a character"""
    k = kmem.kernel(built.dir + "/clist", built.tools, extra=CLIST)
    with open(k[1], "rb") as f:
        o = aout.read(f.read())
    after = ["cpu u8000"]
    for i in (1, 2, 3):
        s = next(x for x in o.symbols if x.name == "_mark%d" % i)
        ovly = getattr(s, "ovly", 0) if s.value >= len(o.text) else 0
        after.append("b <<%d>>%%%X" % (4 + ovly if ovly else 0, s.value))
    after += ["g 300000000", "r", "g 300000000", "r", "g 300000000", "r"]
    r = kmem.run(built.dir + "/clrun", k, files(built), [], timeout=300, after=after)
    # "g" and "r" report the same stop: each value once
    cycles = list(dict.fromkeys(int(x) for x in re.findall(r"c-cyc=(\d+)", r.log)))
    assert len(cycles) >= 3, r.log[-3000:]
    a, b, c = cycles[-3:]
    us = ((c - b) - (b - a)) / 1000 / HZ * 1e6
    print("\nputc+getc: %.0f us" % us)
    assert 0 < us < 2000
