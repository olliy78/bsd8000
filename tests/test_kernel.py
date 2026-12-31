"""The kernel of BSD 8000 (plan M3.2): it links from the configuration, keeps the limits of the design, and `make`
in the guest builds the same bytes as tools/kbuild.py on the host."""
import os
import shutil
import types

import pytest

import aout
import env
import kbuild
import kcalls
import libccmd
import ovcheck
import tc
from test_toolchain import Guest

pytestmark = pytest.mark.system

BASE_MAX, OVERLAY_MAX, DATA_END = 40 * 1024, 24 * 1024, 0xB000
FREE = 2048                     # left in the base and in each overlay for M3.3 to M3.5


@pytest.fixture(scope="module")
def chain(c1tools, tmp_path_factory):
    """stage 2 of the tool chain (through the cache)"""
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2)


@pytest.fixture(scope="module")
def built(chain, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("kernel"))
    builder, report, messages = kbuild.build(d, chain.tools)
    with open(os.path.join(d, "unix"), "rb") as f:
        data = f.read()
    return types.SimpleNamespace(dir=d, builder=builder, report=report, data=data, obj=aout.read(data))


def test_it_links_without_undefined_or_double_names(built):
    """ld -X refuses neither by itself: kbuild.link raises for both; the symbols of the objects say the same"""
    defined, undefined, common = {}, set(), set()
    for name in built.builder.kernel.link:
        if not name.endswith(".o"):
            continue
        with open(os.path.join(built.builder.build, name), "rb") as f:
            o = aout.read(f.read())
        for s in o.symbols:
            if not s.type & aout.N_EXT:
                continue
            if s.type & aout.N_TYPE == aout.N_UNDF:
                (common if s.value else undefined).add(s.name)
            else:
                assert s.name not in defined, (s.name, name, defined[s.name])
                defined[s.name] = name
    # ld itself defines the ends of the segments
    assert undefined - set(defined) - common - {"_etext", "_edata", "_end"} == set()
    assert built.obj.magic == 0xE831


def test_the_sizes(built):
    o = built.obj
    assert len(o.text) <= BASE_MAX - FREE
    assert [len(v) > 0 for v in o.overlays[:4]] == [True, True, True, False]
    assert all(len(v) <= OVERLAY_MAX for v in o.overlays)
    assert len(o.data) + o.bss <= DATA_END
    assert "NOT BOOTABLE" not in built.report
    # the free space of the overlays, without the rounding of ld
    used = [0, 0, 0]
    for k, names in enumerate(built.builder.kernel.overlays):
        for name in names:
            with open(os.path.join(built.builder.build, name), "rb") as f:
                used[k] += len(aout.read(f.read()).text)
    assert all(n <= OVERLAY_MAX - FREE for n in used), used


def symbol(o, name):
    s = o.symbol(name)
    assert s is not None, name
    return s.value


def test_the_fixed_places(built):
    """scb.o first: its data are 0000 to 03FF of the data space; the u page is at F000 and is no part of the file"""
    o = built.obj
    assert symbol(o, "scbfix") == 0 and symbol(o, "_u") == 0xF000
    others = [s.value for s in o.symbols if s.type & aout.N_EXT and s.type & aout.N_TYPE in (aout.N_DATA, aout.N_BSS)]
    assert min(others) >= 0x400


def test_the_table_sizes(built):
    """the tables of param.c for MAXUSERS 6 (conf/BSD8000), as the values in the data of the kernel"""
    o = built.obj
    value = {n: int.from_bytes(o.data[symbol(o, "_" + n):symbol(o, "_" + n) + 2], "big")
             for n in ("nproc", "ntext", "ninode", "nfile", "ncallout", "nbuf")}
    assert value == {"nproc": 52, "ntext": 32, "ninode": 96, "nfile": 96, "ncallout": 22, "nbuf": 32}


def test_the_thunks_and_ovcheck(built, tmp_path):
    p = ovcheck.Program(built.data)
    assert p.thunksize == ovcheck.KTHUNKSIZ and len(p.thunks) > 100
    end = len(built.obj.text)
    for address, (overlay, function) in p.thunks.items():
        start = (end + 0xFFF) & ~0xFFF
        assert 1 <= overlay <= 3 and start <= function < start + len(built.obj.overlays[overlay - 1])
    # longjmp is a jump to resume() (mch_map.s), which jumps through the pc of the label
    leaves, unknown = p.check(["csv", "cret", "kov", "setjmp", "longjmp"], allow=["csv", "kov", "longjmp", "resume"])
    assert leaves == [] and unknown == []


def test_counter_ovcheck_sees_a_way_into_an_overlay(built):
    leaves, _ = ovcheck.Program(built.data).check(["sleep", "panic"], allow=["csv", "kov", "longjmp", "resume"])
    assert any("overlay" in line for line in leaves)


def test_the_depth_of_the_return_stack(built):
    """kcalls.py finds the thunks that ld made, and its bound for the deepest chain plus one interrupt fits"""
    graph = kcalls.Graph(built.builder.build)
    region = kcalls.regions(built.builder.kernel)
    assert len(graph.thunked(region)) == len(ovcheck.Program(built.data).thunks)
    system, interrupt = (graph.depth(region, roots)[0] for roots in (kcalls.ROOTS, kcalls.INTERRUPTS))
    assert system > 0 and interrupt > 0 and system + interrupt <= 64, (system, interrupt)


def test_counter_an_indirect_call_that_is_not_listed(built, monkeypatch):
    monkeypatch.delitem(kcalls.INDIRECT, "physio")
    with pytest.raises(ValueError, match="physio"):
        kcalls.Graph(built.builder.build)


def test_two_builds_are_equal(chain, built, tmp_path):
    kbuild.build(str(tmp_path / "second"), chain.tools, cache=None)
    with open(tmp_path / "second" / "unix", "rb") as f:
        assert f.read() == built.data
    for name in (str(tmp_path), built.dir, tc.env.ROOT, os.path.expanduser("~")):
        assert name.encode() not in built.data


@pytest.fixture(scope="module")
def makeroot(chain, tmp_path_factory):
    """the installed tool chain with make, sh and rm of 2.11BSD, built by it"""
    root = str(tmp_path_factory.mktemp("root"))
    tc.install(chain, root)
    commands = libccmd.Commands(tmp_path_factory.mktemp("cmds"), types.SimpleNamespace(tools=chain.tools))
    for name in ("make", "sh", "rm"):
        shutil.copy(commands.build(name), os.path.join(root, "bin", name))
    return root


def guest_make(makeroot, directory, edits=None):
    """config on the host, `make` in the guest -> the bytes of unix"""
    g = Guest(makeroot, directory)
    src = kbuild.stage_sources(os.path.join(directory, "host"), edits)
    kbuild.configure(src)
    shutil.copytree(src, g.work, symlinks=True, dirs_exist_ok=True)
    top, g.work = g.work, os.path.join(g.work, "sys", kbuild.MACHINE)
    # Guest mounts the working directory as /w; mount the top of the sources there
    status, out = run_in(g, top, g.work)
    assert status == 0 and os.path.isfile(os.path.join(g.work, "unix")), (status, out[-4000:])
    g.clean()
    with open(os.path.join(g.work, "unix"), "rb") as f:
        return f.read()


def run_in(g, top, cwd):
    import subprocess
    cmd = [tc.m8krun.program(), "--abi", "bsd", "-r", g.root, "-m", "/w=" + top, "-m", "/tmp=" + g.tmp,
           "--", "/bin/make"]
    r = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=1800)
    return r.returncode, r.stdout.decode("latin-1")


def test_make_in_the_guest_builds_the_same_kernel(makeroot, built, tmp_path):
    data = guest_make(makeroot, str(tmp_path / "guest"))
    assert len(data) == len(built.data) and data == built.data


# the C forms of scanc, locc and copystr give the values of the PDP-11 routines (pdp/mch_xxx.s)
CSTR = """
char t[256], to[8];
int inode[1];                   /* mch_cstr.o names it through h/inode.h */
main()
{
	unsigned n;
	int r;
	t['c'] = 4;
	printf("%d %d %d\\n", scanc(5, "abcde", t, 4), scanc(5, "abcde", t, 2), scanc(0, "c", t, 4));
	printf("%d %d %d\\n", locc('b', 5, "abcde"), locc('z', 5, "abcde"), locc('a', 0, "a"));
	n = 99;
	r = copystr("abc", to, 8, &n);
	printf("%d %u %s\\n", r, n, to);
	r = copystr("abcdef", to, 3, &n);
	printf("%d %u\\n", r, n);
	r = copystr("a", to, 0, &n);
	printf("%d %u %d\\n", r, n, copystr("a", to, 2, (unsigned *)0));
	exit(0);
}
"""


def test_the_string_routines(built, tmp_path):
    b = built.builder
    with open(os.path.join(b.build, "cstr_main.c"), "w") as f:
        f.write(CSTR)
    b.compile("cstr_main.c", "cstr_main.o")
    out = os.path.join(b.build, "cstr")
    tc.link([os.path.join(b.build, n) for n in ("cstr_main.o", "mch_cstr.o")], out, b.tools)
    status, text = tc.run_guest(out, [], b.build, abi="bsd")
    assert (status, text) == (0, "3 0 0\n4 0 0\n0 4 abc\n2 3\n2 0 0\n")


def test_checksys_refuses_too_large_segments(chain, built, tmp_path):
    """the limits of checksys, with segments that are too large: the kernel linked with other objects"""
    b = built.builder
    check = b.program(b.kernel.checksys, "checksys", b.kernel.opt)
    with open(os.path.join(b.build, "unix"), "rb") as f:
        good = f.read()

    def refused(name, at, value, message):
        data = bytearray(good)
        data[at:at + 2] = value.to_bytes(2, "big")
        with open(os.path.join(b.build, name), "wb") as f:
            f.write(data)
        status, out = tc.run_guest(check, [name], b.build, abi="bsd")
        assert status != 0 and message in out, (status, out)

    # the header: magic, text, data, bss, ...; then max_ovl and the 15 sizes of the overlays
    refused("u.base", 2, BASE_MAX + 2, "base segment is")
    refused("u.data", 6, DATA_END - len(built.obj.data) + 2, "data is")
    refused("u.ov", 16 + 2, OVERLAY_MAX + 2, "overlay 1 is")
    refused("u.four", 16 + 2 + 3 * 2, 2, "overlay 4 is not empty")
