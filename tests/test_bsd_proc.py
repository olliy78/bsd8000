"""`m8krun --abi bsd`: processes, signals, job control, time, ids, the terminal (plan M1.5)."""
import pytest

import bsdutil
from bsdprog import build, check      # noqa: F401 (fixture)

pytestmark = pytest.mark.system


@pytest.mark.parametrize("name", ["proc", "vfork", "exec", "sig", "intr", "sigret", "pgrp", "time", "ids", "ovm"])
def test_program(build, tmp_path, name):
    check(build, tmp_path, name)


def test_terminal(build, tmp_path):
    status, out = bsdutil.terminal(build("tty"), tmp_path, [(b"ready line\n", b"helo\x7flo\n"), (b"ready key\n", b"k"),
                                                            (b"ready child\n", b"abc\n")])
    assert out.decode("latin-1").splitlines() == bsdutil.expected("tty").decode("latin-1").splitlines()
    assert status == 0
