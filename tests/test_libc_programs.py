"""The test programs of tests/data/bsd, linked with the libc of 2.11BSD (plan M1.6) instead of the generated stubs: the
same expected output (tests/test_bsd_files.py, tests/test_bsd_proc.py).  Added to the libc: what the programs need of the
stubs that no libc has (nosys8, regchk, the overlay switch _ovsw)."""
import os
import subprocess

import pytest

import bsdprog
import bsdutil
import libcutil
import tc
import test_bsd_files
import test_bsd_proc
from test_bsd_proc import test_terminal  # noqa: F401 -- run again, with the fixture below

pytestmark = pytest.mark.system


def extra():
    """nosys8, regchk (args.c), _ovsw (ovm.c), and the calls getpgrp and getlogin as the kernel has them (ids.c, pgrp.c):
    the getpgrp stub of PL500 is in NOERROR and getlogin() of the libc is another interface"""
    raw = "".join(bsdutil.function(n, ["sc\t#%%%X" % num, "jr\tc,%s" % bad, "ret", "%s:" % bad, "ld\t_errno,r2",
                                       "ld\tr2,#%FFFF", "ld\tr3,#%FFFF", "ret"])
                  for n, num, bad in (("_getpgrp", 81, "l_bad2"), ("_getlogin", 39, "l_bad3")))
    return (bsdutil.HEAD % "extra" +
            "".join("X\t%s\t%s\n" % x for x in (("csv", "PR"), ("cret", "PR"), ("_regs", "A[%40 B]"),
                                                ("_regsp", "A[%2 B]"), ("_regsq", "A[%2 B]"))) +
            bsdutil.function("_nosys8", ["sc\t#%8", "jr\tc,l_bad", "ret", "l_bad:", "ld\t_errno,r2", "ld\tr2,#%FFFF",
                                         "ld\tr3,#%FFFF", "ret"]).replace("E\nl_bad:", "l_bad:") +
            raw + bsdutil.regchk() +
            bsdutil.function("_ovsw", ["ld\tr0,%2(SP)", "sc\t#%FF", "ld\tr2,r0", "ret"]) +
            "end extra_\n").replace("X\tcsv\tPR\n", "X\tcsv\tPR\nX\t_errno\tW\n")


class Builder(bsdutil.Builder):
    """bsdutil.Builder with crt0 and libc.a of the tree"""

    def __init__(self, directory, **kw):
        self.dir = str(directory)
        self.include = tc.include_tree()
        self.tools = tc.Toolset.bsd(outdir=os.path.join(self.dir, "libc"), **kw)
        self.common = [self.compile_text("extra.s", extra(), self.tools),
                       tc.compile(os.path.join(bsdutil.DATA, "util.c"), self.dir, self.tools, stop="o",
                                  defines=["z8001"]).path]

    def overlaid(self, name, base, overlays):
        def obj(n):
            return tc.compile(os.path.join(bsdutil.DATA, n + ".c"), self.dir, self.tools, opt=True,
                              defines=["z8001"]).path

        items = [obj(n) for n in base]
        for group in overlays:
            items += ["-Z"] + [obj(n) for n in group]
        return tc.link(items + ["-Y"] + self.common, os.path.join(self.dir, name), self.tools, separate=True).path


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    builder = Builder(tmp_path_factory.mktemp("bsdlibc"))
    built = {}

    def program(name):
        if name not in built:
            overlays = bsdprog.OVERLAYS.get(name)
            built[name] = builder.overlaid(name, [name], overlays) if overlays else builder.program(name)
        return built[name]

    return program


def names(test):
    """the programs of a test of tests/test_bsd_*.py"""
    return [n for mark in test.pytestmark if mark.name == "parametrize" for n in mark.args[1]]


def test_program(build, tmp_path, name):
    bsdprog.check(build, tmp_path, name)


test_program = pytest.mark.parametrize(
    "name", names(test_bsd_files.test_program) + names(test_bsd_proc.test_program))(test_program)


def test_counter_stub(tmp_path):
    """a libc whose pipe stores only the first descriptor"""
    bad = Builder(tmp_path / "b", edits={"z8001/sys/pipe.s": [("ld\t%2(r1),r3", "ld\t%2(r1),r2")]})
    with pytest.raises((AssertionError, subprocess.TimeoutExpired)):
        bsdprog.check(bad.program, tmp_path, "pipe", timeout=20)
