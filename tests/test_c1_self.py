"""c1 over the test programs of ccom (lib/ccom/TEST), and the self-compilation: the c0 that stage 1 makes of c0's own
sources writes the same intermediate files as the stage 1 c0."""
import os
import shutil

import pytest

import c0util
import tc
from test_c0_corpus import EXPECTED, TEST

pytestmark = pytest.mark.system
ACCEPTED = sorted(n for n, message in EXPECTED.items() if message is None)
# lib/ccom/TEST/README: tst_rhh.c shows a compiler that runs out of registers
C1_MESSAGES = {}


@pytest.mark.parametrize("name", ACCEPTED)
def test_corpus(c1tools, tmp_path, name):
    includes = [tc.CCOM]
    if name == "tpr.c":
        (tmp_path / "h").mkdir()
        shutil.copy(os.path.join(tc.env.ROOT, "usr", "include", "setjmp.h"), tmp_path / "h")
        includes.append(str(tmp_path / "h"))
    source = os.path.join(TEST, name)
    if name in C1_MESSAGES:
        with pytest.raises(tc.ToolError) as e:
            tc.compile(source, str(tmp_path), c1tools, includes=includes)
        assert e.value.passname == "c1" and C1_MESSAGES[name] in e.value.output
    else:
        assert os.path.getsize(tc.compile(source, str(tmp_path), c1tools, includes=includes).path) > 0


def test_stage2_c0_is_identical(c1tools, tmp_path):
    """c0 compiled by stage 1 (without the optimizer: the code of c1 alone) does on its own sources what c0 of stage 1
    does"""
    stage2 = c1tools.replace(c0=tc.build_c0(c1tools, str(tmp_path / "stage2"), opt=False))
    for name in tc.C0_MODULES:
        source = os.path.join(tc.CCOM, name)
        a = tc.compile(source, str(tmp_path / "1"), c1tools, stop="c0", defines=["z8001"], cache=None)
        b = tc.compile(source, str(tmp_path / "2"), stage2, stop="c0", defines=["z8001"], cache=None)
        assert len(c0util.code(a)[0]) > 100
        assert c0util.code(a) == c0util.code(b) and a.messages == b.messages, name
