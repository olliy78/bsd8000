"""Counter-checks: broken builds of cpp are found by the checks of test_cpp.py."""
import pytest

import cpputil
import tc
from test_cpp import check_arithmetic, check_elif, check_long_names

pytestmark = pytest.mark.system

FAULTS = {
    "names cut to 8": ({"cpp.h": [("#define\tMAXIDSZ\t63", "#define\tMAXIDSZ\t8")]}, check_long_names),
    "#elif always true": ({"token.c": [("else if (exprline())\n\t\t\ttrulvl++;", "else if (exprline() || 1)\n\t\t\ttrulvl++;")]},
                          check_elif),
    "wrong sign in #if": ({"cpc.c": [("case '-': n1->nd_val -= n2->nd_val;", "case '-': n1->nd_val += n2->nd_val;")]},
                          check_arithmetic),
    "#if value cut to int": ({"cpc.c": [("return n1.nd_val != 0;", "return (int)n1.nd_val;")]}, check_arithmetic),
    "leaf marks of 32 bits": ({"cpp.c": [("#if defined(pdp11) || defined(z8001)\t\t/* 16 bit int */", "#ifdef pdp11")]},
                              check_long_names),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_fault_is_found(c1tools, tmp_path, fault):
    edits, check = FAULTS[fault]
    broken = tc.build_cpp(c1tools, str(tmp_path / "build"), edits=edits)
    check(c1tools.cpp, tmp_path)
    with pytest.raises(AssertionError):
        check(broken, tmp_path)
