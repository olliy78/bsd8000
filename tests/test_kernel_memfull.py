"""Memory runs out (plan M3.4): a kernel with little memory and the swap area in the memory disk runs a program that
makes several times the processes that memory holds; they are swapped out and in, each keeps its data, and afterwards
all memory and all swap are free again.  (With the swap area full too the kernel panics as PL500 does.)"""
import pytest

import kmem
from kmemfix import DATA, Built

pytestmark = pytest.mark.system

PAGES = 96              # 384 KB: the kernel, and room for a handful of the processes


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    built = Built(tmp_path_factory.mktemp("kfull"))
    built.kernel = kmem.kernel(built.dir + "/full", built.tools, pages=PAGES)
    files = {"/etc/init": built.lib.program("init", [DATA + "/init.c"]),
             "/bin/many": built.lib.program("many", [DATA + "/many.c"], includes=[DATA])}
    args = [built.symbol("_coremap"), built.symbol("_swapmap"), "7530", "14"]        # hexadecimal: 30000 bytes for each of 20 processes
    return kmem.run(built.dir + "/run", built.kernel, files, [("many", args)], timeout=900)


def test_more_processes_than_memory_holds(run):
    assert run.file("/out/status") == "many 0000\n", run.screen
    out = run.file("/out/many").splitlines()
    assert "panic" not in run.screen
    assert out[0] == "processes 20, then 0", out
    assert int(out[1].split()[2]) > 0, "the swap area was not used: " + out[1]
    assert out[2:] == ["ok each process kept its own data", "ok as many the second time", "ok all memory is free again",
                       "ok all swap is free again"], out
