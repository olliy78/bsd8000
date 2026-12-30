"""Counter-checks of plan M4.5: a deliberate error in a source must be found by the tests of the commands."""
import pytest

import cmdutil
import test_commands_session
import test_commands_sh
import test_commands_system

pytestmark = pytest.mark.system


def test_sh_without_needbrk(tmp_path):
    """sh without the memory fix of the port loses long strings"""
    system = cmdutil.System(tmp_path / "sys", test_commands_sh.NAMES, edits={"sh": {"stak.c": [
        ("WHILE brkend<top ORF (unsigned)(brkend-top)<BRKRSRV", "WHILE 0")]}})
    work = tmp_path / "w"
    work.mkdir()
    with pytest.raises(AssertionError):
        test_commands_sh.test_long_variables(system, work)


def test_more_with_the_pdp_byte_order(tmp_path):
    """more without the correction shows object files as text"""
    system = cmdutil.System(tmp_path / "sys", test_commands_system.NAMES, edits={"more": {"more.c": [
        ("switch ((c << 8 | (*f->_p & 0377)) & 0177777) {", "switch ((c | *f->_p << 8) & 0177777) {")]}})
    work = tmp_path / "w"
    work.mkdir()
    with pytest.raises(AssertionError, match="Not a text file"):
        test_commands_system.test_more(system, work)


def test_wc_that_counts_no_lines(tmp_path):
    system = cmdutil.System(tmp_path / "sys", test_commands_session.NAMES, edits={"wc": {"wc.c": [
        ("linect++;", "linect += (linect != 0);")]}})
    work = tmp_path / "w"
    work.mkdir()
    with pytest.raises(AssertionError, match="== setup"):
        test_commands_session.session(system, work)
