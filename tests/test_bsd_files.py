"""`m8krun --abi bsd`: arguments and registers, files, directories, descriptors (plan M1.5)."""
import pytest

import bsdutil
from bsdprog import build, check      # noqa: F401 (fixture)

pytestmark = pytest.mark.system


@pytest.mark.parametrize("name", ["args", "layout", "file", "dir", "stat", "link", "pipe", "chroot", "misc"])
def test_program(build, tmp_path, name):
    check(build, tmp_path, name)


def test_the_usr_of_a_root_is_not_hidden(build, tmp_path):
    """-r ROOT: the private /usr/tmp must not hide ROOT/usr (cc in a root directory finds no header otherwise)"""
    (tmp_path / "root" / "usr" / "include").mkdir(parents=True)
    (tmp_path / "root" / "usr" / "include" / "probe").write_text("12345")
    r = bsdutil.run(build("rootdir"), tmp_path, options=["-r", str(tmp_path / "root")])
    assert r.stdout.decode("latin-1").splitlines() == ["stat /usr/include/probe 0", "size 5", "stat /usr/tmp 0",
                                                       "create in /usr/tmp 0", "same inode 1"]
    assert r.returncode == 0
