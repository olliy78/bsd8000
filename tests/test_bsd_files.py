"""`m8krun --abi bsd`: arguments and registers, files, directories, descriptors (plan M1.5)."""
import pytest

from bsdprog import build, check      # noqa: F401 (fixture)

pytestmark = pytest.mark.system


@pytest.mark.parametrize("name", ["args", "layout", "file", "dir", "stat", "link", "pipe", "chroot", "misc"])
def test_program(build, tmp_path, name):
    check(build, tmp_path, name)
