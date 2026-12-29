"""tools/cvopt.py: the converter of the code tables of c1.

The port was measured once against mutos8k (commit fa076a00): for its unchanged mutos-plus/userspace/c1/table.s,
cvopt.convert(text) is byte for byte the committed table_z8k.s,
sha256 6094fb1570bd265151afae08379df86dc0680ffc09ef9f6d7da0ba965dcacc81.  The sample below needs no other project."""
import hashlib

import cvopt

SAMPLE = """/ sample
.globl\t_regtab
_regtab=.
\twv 106,cr106
\twv 0
cr106:
%z,n
\txor\tR,R

%[t5a77:]
%rb,n
\tldB1\tR,A1

%a,n
%\t[t5a77]
"""


def test_sample():
    out = cvopt.convert(SAMPLE)
    assert hashlib.sha256(out.encode("ascii")).hexdigest() == \
        "3918ed4ed014b442f3b32f25125fd5a4085739f33ab01ded02175b3b75cd692c"
    # the templates are strings of byte values, "%[name]" shares the one of another header line
    assert out.count("WV t5a77") == 1 and "BV %6C;BV %64;BV %43;BV %C9" in out
    assert "G\t_table\tPR" in out and out.endswith("end table_\n")


def test_strings_in_the_data_segment():
    """data_strings puts the templates (referenced from the regtab et al. arrays by address) where those arrays are,
    not into a separate procedure (needed with separate instruction and data space: a pointer between the two
    cannot cross spaces)"""
    without, with_ = cvopt.convert(SAMPLE), cvopt.convert(SAMPLE, data_strings=True)
    assert without != with_
    assert "G\t_table\tPR" in without and "G\t_table\tPR" not in with_
