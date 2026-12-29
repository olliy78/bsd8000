"""The operator cases of tests/c1model.py (every operator with every pair of types) with the optimizer: all right.
Seeds 2 to 9 are run by hand: python3 -I tests/test_c2_expr.py 2 3 4 5 6 7 8 9"""
import os
import pathlib
import sys
import tempfile

import pytest

if __name__ == "__main__":      # python3 -I does not put the directory of the script on the path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import conftest     # noqa: F401  (the path to tools)

import c1model
import tc
from test_c1_expr import differences

pytestmark = pytest.mark.system


def test_operators_and_types_optimized(c1tools, tmp_path):
    wrong, count = differences(c1tools, tmp_path, opt=True)
    assert count > 1100
    cases = {c.name: c for c in c1model.cases(1)}
    assert not wrong, "%d of %d cases\n%s" % (len(wrong), count, "".join(cases[n].text() for n in wrong[:5]))


def main(argv):
    tools = tc.Toolset.stage1()
    bad = 0
    for seed in map(int, argv):
        with tempfile.TemporaryDirectory(dir=os.path.join(tc.WORK, "tmp")) as d:
            wrong, count = differences(tools, pathlib.Path(d), seed, opt=True)
        print("seed %d: %d of %d cases wrong %s" % (seed, len(wrong), count, wrong), flush=True)
        bad += len(wrong)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
