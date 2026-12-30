"""Programs with overlays under m8krun (plan M1.2 and M1.3): ld -Z/-Y, the run time of gen/ovhndlr.s, setjmp and longjmp
of seed/ovjmp.s, the object file tools with E830 and E831."""
import os
import re
import struct

import pytest

import aout
import c1util
import ovutil
import tc
from objutil import guest

pytestmark = pytest.mark.system
NOPS = 12000                        # 24 KB in each of the three overlays
ADD = {"slidea": 1, "slideb": 2, "slidec": 3}


def calls_files(nops):
    files = {n: ovutil.source(n) for n in ("ovm.c", "ova.c", "ovb.c", "ovc.c")}
    for name, k in ADD.items():
        files[name + ".s"] = ovutil.pad(name, nops, k)
    return files


BASE = ["ovm.c"]
GROUPS = [["ova.c", "slidea.s"], ["ovb.c", "slideb.s"], ["ovc.c", "slidec.s"]]


def build_calls(tools, directory, opt=False, **kw):
    """the program with more than 64 KB of text and the same objects without overlays and without the padding"""
    d = str(directory)
    objs = ovutil.objects(tools, d + "/big", calls_files(NOPS), opt)
    small = ovutil.objects(tools, d + "/small", calls_files(0), opt)
    over = ovutil.link(tools, objs, d + "/over", BASE, GROUPS, **kw)
    flat = ovutil.link(tools, small, d + "/flat", BASE + [n for g in GROUPS for n in g])
    return over, flat


@pytest.fixture(scope="module")
def calls(c1tools, tmp_path_factory):
    d = tmp_path_factory.mktemp("calls")
    return build_calls(c1tools, d)


def test_calls(calls, tmp_path):
    over, flat = calls
    o = ovutil.load(over)
    total = len(o.text) + sum(len(v) for v in o.overlays)
    assert o.magic == aout.A_MAGIC6 and total > 65536, (o.magic, total)
    assert aout.check(over) == []
    assert ovutil.output(over, tmp_path) == ovutil.output(flat, tmp_path)


def test_calls_optimized(c1tools, tmp_path):
    over, flat = build_calls(c1tools, tmp_path, opt=True)
    assert ovutil.output(over, tmp_path) == ovutil.output(flat, tmp_path)


def test_not_separate(c1tools, tmp_path):
    """E830: read-only text and data in one space (-n)"""
    d = str(tmp_path)
    objs = ovutil.objects(c1tools, d + "/o", calls_files(100))
    over = ovutil.link(c1tools, objs, d + "/over", BASE, GROUPS, separate=False, options=["-n"])
    flat = ovutil.link(c1tools, objs, d + "/flat", BASE + [n for g in GROUPS for n in g])
    assert ovutil.load(over).magic == aout.A_MAGIC5
    assert ovutil.output(over, tmp_path) == ovutil.output(flat, tmp_path)


def test_layout(calls):
    """pages, thunks only where needed, `_name' the thunk and `~name' the function, direct calls in an overlay"""
    o = ovutil.load(calls[0])
    base = len(o.text)
    assert base % 4096 == 0 and all(len(v) % 4096 == 0 for v in o.overlays)
    assert o.max_ovl == max(len(v) for v in o.overlays)
    text = aout.words(o.text)
    for name, k in (("a1", 1), ("a2", 1), ("b1", 2), ("c1", 3), ("basef", 0)):
        s = ovutil.symbol(o, "_" + name)
        assert s.ovly == k and s.value < base
        if not k:
            continue
        real = ovutil.symbol(o, "~" + name)
        assert real.ovly == k and real.value >= base
        # push @r15,#real; jp ovhndlr<k>
        w = text[s.value // 2:s.value // 2 + 4]
        assert w == [0x0DF9, real.value, 0x5E08, ovutil.symbol(o, "ovhndlr%x" % k).value], (name, w)
    # getsq() is only called by the base, sq only has its address taken in its own overlay: both have thunks, and
    # the static sq has one without a symbol
    static = ovutil.symbol(o, "~sq").value
    assert static in [text[i + 1] for i in range(len(text) - 3) if text[i] == 0x0DF9]
    # the call of a2 in a1 goes to the function itself
    a1 = ovutil.symbol(o, "~a1").value
    a2 = ovutil.symbol(o, "~a2").value
    ov = aout.words(o.overlays[0])
    end = (ovutil.symbol(o, "~geta2").value - base) // 2 if ovutil.symbol(o, "~geta2").value > a1 else len(ov)
    part = ov[(a1 - base) // 2:]
    called = [part[i + 1] for i in range(len(part) - 1) if part[i] == 0x5F00]
    assert a2 in called and ovutil.symbol(o, "_a2").value not in called


# ---- the side table

def depth_program(tools, directory):
    names = ["depth.c", "dep_a.c", "dep_b.c", "dep_c.c"]
    objs = ovutil.objects(tools, str(directory) + "/o", {n: ovutil.source(n) for n in names})
    return ovutil.link(tools, objs, str(directory) + "/a.out", names[:1], [[n] for n in names[1:]])


def test_depth(c1tools, tmp_path):
    """128 nested calls through thunks fit into the side table, 129 end the program with a message and SIGIOT"""
    program = depth_program(c1tools, tmp_path)
    assert ovutil.output(program, tmp_path, "128") == "start\nsum 128\n"
    status, text = ovutil.run(program, tmp_path, "129")
    assert status != 0 and "overlay stack overflow" in text and "sum" not in text, (status, text)


# ---- setjmp and longjmp

JUMPED = "out 1000 bad 0\nlocal 1000 bad 0\nafter 11 2 3\n"
JMP = ["jmpm.c", "jmpa.c", "jmpb.c", "jmpc.c"]


def jump_program(tools, directory, jmp=ovutil.SEEDJMP):
    d = str(directory)
    files = {n: ovutil.source(n) for n in JMP}
    with open(jmp) as f:
        files["ovjmp.s"] = f.read()
    objs = ovutil.objects(tools, d + "/o", files)
    return ovutil.link(tools, objs, d + "/a.out", ["jmpm.c", "ovjmp.s"], [[n] for n in JMP[1:]])


def test_longjmp(c1tools, tmp_path):
    assert ovutil.output(jump_program(c1tools, tmp_path), tmp_path) == JUMPED


# ---- signals

SIG = ["sigm.c", "siga.c", "sigb.c", "sigc.c"]
JUMPS = 450


def signal_program(tools, directory):
    d = str(directory)
    files = {n: ovutil.source(n) for n in SIG}
    with open(ovutil.SEEDJMP) as f:
        files["ovjmp.s"] = f.read()
    objs = ovutil.objects(tools, d + "/o", files)
    return ovutil.link(tools, objs, d + "/a.out", ["sigm.c", "ovjmp.s"], [[n] for n in SIG[1:]])


@pytest.fixture(scope="module")
def sig(c1tools, tmp_path_factory):
    d = tmp_path_factory.mktemp("sig")
    program = signal_program(c1tools, d)
    value = re.fullmatch(r"plain (-?\d+)\n", ovutil.output(program, d, "plain")).group(1)
    return program, value


def sweep(program, directory, value, timeout=600):
    """one signal at every instruction of the workload -> the number of positions"""
    text = ovutil.output(program, directory, "sweep", timeout=timeout)
    m = re.fullmatch(r"child (-?\d+) (\d+) (\d+)\npositions (\d+) status (\d+)\n", text)
    assert m, text[-2000:]
    got, signals, bad, positions, status = m.groups()
    assert (got, bad, status) == (value, "0", "0") and signals == positions, text
    return int(positions)


def test_signal_at_every_instruction(sig, tmp_path):
    positions = sweep(sig[0], tmp_path, sig[1])
    assert positions > 1000, positions


def test_longjmp_out_of_a_signal(sig, tmp_path):
    """the handler leaves by longjmp at each of the first instructions of the workload, switches included"""
    program, value = sig
    text = ovutil.output(program, tmp_path, "jump", "0", str(JUMPS), timeout=600)
    lines = text.splitlines()
    assert lines[-1] == "jumps %d" % JUMPS, text[-2000:]
    assert lines[:-1] == ["jumped %s 0" % value] * JUMPS, [l for l in lines if l != "jumped %s 0" % value][:5]


# ---- counter-checks: each of these run times has one fault, and the test above that has to see it does

def test_counter_ovret_does_not_switch_back(c1tools, tmp_path):
    bad = ovutil.helpers_edited(c1tools, tmp_path, {"ovhndlr.s": [
        ("\tcp\tr0,r3\n\tjr\teq,ov4\n\tsc\t#%FF\nov4:", "\tcp\tr0,r3\n\tjr\teq,ov4\nov4:")]})
    over, flat = build_calls(bad, tmp_path)
    status, text = ovutil.run(over, tmp_path)
    assert status != 0 or text != ovutil.output(flat, tmp_path)


def test_counter_release_before_read(c1tools, tmp_path, sig):
    """ovret gives up its entry before it has read it: right without signals, wrong with a handler that calls"""
    bad = ovutil.helpers_edited(c1tools, tmp_path, {"ovhndlr.s": [
        ("\tld\tr3,%4(r1)\n\tld\t%8(r15),r3\n\tld\tr3,%2(r1)\n\tld\tr0,%6(r1)\n\tclr\t@r1\n\tld\tovtop,r1\n",
         "\tclr\t@r1\n\tld\tovtop,r1\n\tld\tr3,%4(r1)\n\tld\t%8(r15),r3\n\tld\tr3,%2(r1)\n\tld\tr0,%6(r1)\n")]})
    program = signal_program(bad, tmp_path)
    assert ovutil.output(program, tmp_path, "plain") == "plain %s\n" % sig[1]
    with pytest.raises(AssertionError, match="status|child"):
        sweep(program, tmp_path, sig[1], timeout=200)


@pytest.mark.parametrize("which, edit, expected", [
    ("no switch", ("\tld\tr0,r3\n\tsc\t#%FF\nlj5:", "\tld\tr0,r3\nlj5:"), None),
    ("entries not freed", ("\tclr\t@r1\n\tjr\tlj4\n", "\tjr\tlj4\n"), "overlay stack overflow"),
])
def test_counter_longjmp(c1tools, tmp_path, which, edit, expected):
    jmp = ovutil.edited(ovutil.SEEDJMP, tmp_path / "src", [edit])
    status, text = ovutil.run(jump_program(c1tools, tmp_path, jmp), tmp_path, timeout=20)
    assert (status, text) != (0, JUMPED)
    if expected:
        assert expected in text, (status, text)


# ---- the object file tools

def test_nm(objtools, calls, tmp_path):
    r = guest(objtools["nm"], str(tmp_path), "over", files={"over": tc._read(calls[0])})
    assert r.status == 0, r.output
    o = ovutil.load(calls[0])
    lines = r.output.splitlines()
    assert len(lines) == len([s for s in o.symbols if s.name])
    for name in ("_a1", "~a1", "~b2"):
        s = ovutil.symbol(o, name)
        want = "%o %s %s %d" % (s.value, "T" if s.type & aout.N_EXT else "t", name, s.ovly)
        assert [l for l in lines if l.strip().lstrip("0") == want.lstrip("0")], (want, [l for l in lines if name in l])


def test_size(objtools, calls, tmp_path):
    r = guest(objtools["size"], str(tmp_path), "over", files={"over": tc._read(calls[0])})
    assert r.status == 0, r.output
    o = ovutil.load(calls[0])
    total = len(o.text) + sum(len(v) for v in o.overlays)
    assert "total text: %d" % total in r.output, r.output
    assert "overlays: %s\n" % ",".join(str(len(v)) for v in o.overlays[:3]) in r.output, r.output


def test_strip(objtools, calls, tmp_path):
    before = tc._read(calls[0])
    r = guest(objtools["strip"], str(tmp_path), "over", files={"over": before})
    assert r.status == 0 and r.output == "", r.output
    after = r.read("over")
    o, stripped = aout.read(before), aout.read(after)
    assert (stripped.magic, stripped.symbols, stripped.flag) == (o.magic, [], 1)
    assert (stripped.text, stripped.overlays, stripped.data) == (o.text, o.overlays, o.data)
    assert len(after) == 48 + len(o.text) + sum(len(v) for v in o.overlays) + len(o.data)
    os.chmod(tmp_path / "over", 0o755)
    assert ovutil.output(tmp_path / "over", tmp_path) == ovutil.output(calls[1], tmp_path)


NLIST = """#include <nlist.h>
struct nlist l[] = { { "_a1" }, { "~a1" }, { "_b1" }, { "_main" }, { 0 } };
main()
{
	int i;

	printf("%d\\n", nlist("over", l));
	for (i = 0; i < 4; i++)
		printf("%u %d %d\\n", l[i].n_value, l[i].n_type, l[i].n_ovly);
	exit(0);
}
"""


def test_nlist(c1tools, calls, tmp_path):
    main = c1util.write(tmp_path, {"t.c": NLIST})[0]
    obj = tc.compile(main, str(tmp_path / "o"), c1tools, **tc.tool_options("nlist", c1tools)).path
    tc.link([obj] + tc.build_nlist(c1tools, str(tmp_path / "n")), str(tmp_path / "a.out"), c1tools, separate=True)
    (tmp_path / "over").write_bytes(tc._read(calls[0]))
    o = ovutil.load(calls[0])
    want = "0\n" + "".join("%d %d %d\n" % (s.value, s.type, s.ovly)
                           for s in [ovutil.symbol(o, n) for n in ("_a1", "~a1", "_b1", "_main")])
    assert ovutil.output(tmp_path / "a.out", tmp_path) == want
