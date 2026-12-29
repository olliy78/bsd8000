"""The stage 1 c0 over the test programs of ccom (lib/ccom/TEST) and over its own sources: the expected result for
each file, and the same output in two runs."""
import os
import shutil

import pytest

import c0util
import tc

pytestmark = pytest.mark.system
TEST = os.path.join(tc.CCOM, "TEST")

# file -> None (accepted) or a message c0 must give, with the reason
EXPECTED = {
    "tpr.c": None,              # dumper of c1 trees; includes c1.h, which needs <setjmp.h> of 2.11BSD
    # Stale: an older dumper for c1 which uses names that c1.h no longer declares (NAND, btree, lbl ...).
    "tprint.c": "NAND undefined",
    "tst_adec.c": None,
    "tst_asm.c": None,
    "tst_assign.c": None,       # with a warning (old assignment operator)
    # Meant to be wrong: README says it "is not syntactically correct"; tst_lgm-g.c is the correct form.
    "tst_lgm.c": "Too many structure initializers",
    "tst_lgm-g.c": None,
    "tst_longsym.c": None,
    "tst_pntint.c": None,       # with warnings (pointer and integer)
    "tst_rhh.c": None,          # fails only in c1 (out of registers)
    "tst_rhh-g.c": None,
    "tst_sgncmp.c": None,
}


def outcome(tools, source, directory, includes):
    """-> (messages, intermediate, strings) of one uncached run; output files are None after an error"""
    try:
        r = tc.compile(source, directory, tools, stop="c0", includes=includes, cache=None)
    except tc.ToolError as e:
        assert e.passname == "c0" and e.status == 1, str(e)
        return e.output, None, None
    return (r.messages,) + c0util.code(r)


def test_every_test_file_is_known():
    assert sorted(f for f in os.listdir(TEST) if f.endswith(".c")) == sorted(EXPECTED)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_corpus(stage1, tmp_path, name):
    includes = [tc.CCOM]
    if name in ("tpr.c", "tprint.c"):
        # only this header of 2.11BSD: the rest of <...> is that of the seed libc
        (tmp_path / "h").mkdir()
        shutil.copy(os.path.join(tc.env.ROOT, "usr", "include", "setjmp.h"), tmp_path / "h")
        includes.append(str(tmp_path / "h"))
    source = os.path.join(TEST, name)
    first = outcome(stage1, source, str(tmp_path / "1"), includes)
    assert outcome(stage1, source, str(tmp_path / "2"), includes) == first
    if EXPECTED[name] is None:
        assert first[1], first[0]
    else:
        assert first[1] is None and EXPECTED[name] in first[0], first[0]


@pytest.mark.parametrize("name", tc.C0_MODULES)
def test_own_sources(stage1, tmp_path, name):
    """the unchanged sources of c0, "unsigned long" included"""
    source = os.path.join(tc.CCOM, name)
    first = outcome(stage1, source, str(tmp_path / "1"), [])
    assert first[1], first[0]
    assert outcome(stage1, source, str(tmp_path / "2"), []) == first
