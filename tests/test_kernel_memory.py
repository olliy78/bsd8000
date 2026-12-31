"""Memory of the kernel on the whole machine (plan M3.4): the kernel with the memory disk (tests/kmem.py) runs the
programs of tests/data/kernel: fork, vfork, wait, pipes, exec of every program format with arguments, EFAULT, brk up
and down, the gap, the stack up to the limit and beyond, the text of a program, overlays with fork and signals."""
import pytest

import kmem
import tc
from kmemfix import DATA, built  # noqa: F401 (fixture)

pytestmark = pytest.mark.system


def lines(*names):
    return ["ok " + n for n in names]


def programs(built):
    """name in /bin -> path on the host"""
    lib, d = built.lib, lib_dir(built)
    out = {n: lib.program(n, ["%s/%s.c" % (DATA, n)], includes=[DATA]) for n in ("proc", "efault", "exec", "mem")}
    mem = list(lib.objects(["%s/mem.c" % DATA], where="m410", includes=[DATA]).values())
    out["mem410"] = tc.link(["-n"] + mem, d + "/mem410", lib.tools).path
    args = list(lib.objects(["%s/args.c" % DATA], where="a", includes=[DATA]).values())
    dummy = lib.objects({"d.c": "dummy() { return 1; }\n"}, where="d")["d.c"]
    over = args + ["-Z", dummy, "-Y"]
    for name, objects, separate in (("args407", args, False), ("args410", ["-n"] + args, False),
                                    ("args411", args, True), ("args430", ["-n"] + over, False),
                                    ("args431", over, True)):
        out[name] = tc.link(objects, "%s/%s" % (d, name), lib.tools, separate=separate).path
    base, a, b = (list(lib.objects(["%s/%s.c" % (DATA, n)], where=n, includes=[DATA]).values())
                  for n in ("ovl", "ovl_a", "ovl_b"))
    for name, separate, first in (("ovl430", False, ["-n"]), ("ovl431", True, [])):
        out[name] = tc.link(first + base + ["-Z"] + a + ["-Z"] + b + ["-Y"], "%s/%s" % (d, name), lib.tools,
                            separate=separate).path
    return out


def lib_dir(built):
    return built.dir + "/lib"


@pytest.fixture(scope="module")
def run(built):
    files = {"/etc/init": built.lib.program("init", [DATA + "/init.c"])}
    files.update({"/bin/" + n: p for n, p in programs(built).items()})
    tests = [("proc", []), ("efault", []), ("exec", []), ("mem", []), ("mem410", ["ro"]), ("ovl430", []),
             ("ovl431", [])]
    r = kmem.run(built.dir + "/run", built.kernel, files, tests, timeout=900)
    r.status = dict(line.split() for line in r.file("/out/status").splitlines())
    return r


def output(run, name):
    assert run.status[name] == "0000", (name, run.status, run.screen)
    return run.file("/out/" + name).splitlines()


def test_fork_vfork_wait_and_pipes(run):
    assert output(run, "proc") == lines("child sees data", "fork", "child status", "parent data untouched",
                                        "vfork shares data", "pipe", "no more children") or \
        output(run, "proc") == lines("fork", "child sees data", "child status", "parent data untouched",
                                     "vfork shares data", "pipe", "no more children")


def test_bad_addresses_give_efault(run):
    assert output(run, "efault") == lines(
        "read into the gap", "write from the gap", "open a bad name", "stat into the gap", "pipe after that",
        "read up to the end of the page", "read over the end of the page", "long read over the end", "odd address")


def test_exec_of_every_format(run):
    """0407, 0410, 0411, 0430 and 0431 with arguments and environment, exec and vfork+execle"""
    out = output(run, "exec")
    long_argument = "".join(chr(ord("a") + i % 26) for i in range(899))
    want = []
    for name in ("407", "410", "411", "430", "431"):
        want += ["argc 3 [x] [one] [two words] env E=1 data 12345 bss 0", "ok /bin/args" + name,
                 "argc 2 [x] [%s] env E=1 data 12345 bss 0" % long_argument, "ok long argument"]
    assert out == want + lines("no such file", "not a program", "bad path")


MEMORY = lines("rest of the last page is zero", "sbrk", "new data is zero", "sbrk down", "data kept",
               "regrown data is zero", "data kept after regrow", "brk too far", "write behind the data: SIGSEGV",
               "read behind the data: SIGSEGV", "jump into the gap: SIGSEGV", "stack grows", "stack overflow: SIGSEGV",
               "core file")


def test_brk_gap_and_stack(run):
    assert output(run, "mem") == MEMORY


def test_shared_text_cannot_be_written(run):
    assert output(run, "mem410") == MEMORY + lines("write into the text: SIGSEGV")


@pytest.mark.parametrize("name", ["ovl430", "ovl431"])
def test_overlays_of_a_program(run, name):
    out = output(run, name)
    assert [l for l in out if l != "ok handler ran"] == lines("calls", "fork in an overlay",
                                                              "signals into the other overlay")
    assert out.count("ok handler ran") == 20


def test_counter_exec_that_clears_the_clicks_only(built, run):
    """exec() that clears the data of the new program only to its last click: the rest of the page shows the old one"""
    k = kmem.kernel(built.dir + "/counter", built.tools, extra={"sys/sys/kern_exec.c": [
        ("numc = (ds + SINCR - 1) & ~(SINCR - 1);", "numc = ds;")]})
    files = {"/etc/init": built.lib.program("init", [DATA + "/init.c"]),
             "/bin/mem": built.lib.program("mem", [DATA + "/mem.c"], includes=[DATA])}
    r = kmem.run(built.dir + "/counterrun", k, files, [("mem", [])], timeout=900)
    assert r.file("/out/mem").splitlines()[0].startswith("FAIL rest of the last page is zero"), r.screen
