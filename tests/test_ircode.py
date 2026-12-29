"""The c0/c1 interface (doc/ccom.md): the decoder on hand made files, on the output of the real c0, and the operator
tables of both passes against each other."""
import glob
import os

import pytest

import c0util
import ircode
import tc


def rec(name, *numbers, tail=b""):
    n = ircode.NUMBER.get(name) or next(k for k, v in ircode.OPERATOR.items() if v == name)
    return bytes([n, 0xfe]) + b"".join(bytes([x & 255, x >> 8]) for x in numbers) + tail


END = b"\x00\xfe"


@pytest.mark.parametrize("data, expected", [
    (END, [("EOFC",)]),
    (rec("SYMDEF", tail=b"_main\0") + END, [("SYMDEF", "_main"), ("EOFC",)]),
    (rec("BDATA", 1, 0x41, 1, 0xff, 0) + END, [("BDATA", 0x41, 0xff), ("EOFC",)]),
    (rec("SWIT", 7, 3, 9, 0xffff, 8, 2, 0) + END, [("SWIT", 7, 3, ((9, 0xffff), (8, 2))), ("EOFC",)]),
    (rec("LCON", 6, 0x1234, 0x5678) + rec("EXPR", 1) + END, [("LCON", 6, 0x1234, 0x5678), ("EXPR", 1), ("EOFC",)]),
    (rec("NAME", 12, 0, tail=b"_x\0") + rec("CON", 0, 5) + rec("ASSIGN", 0) + rec("EXPR", 2) + END,
     [("NAME", 0, 12, "_x"), ("CON", 0, 5), ("ASSIGN", 0), ("EXPR", 2), ("EOFC",)]),
])
def test_records(data, expected):
    assert ircode.decode(data) == expected


@pytest.mark.parametrize("data, message", [
    (b"", "end of file"),
    (END + b"\0", "after EOFC"),
    (b"\x15\x00", "no operator mark"),
    (rec("CON", 0, 5) + END, "inside an expression"),               # tree without EXPR
    (rec("CON", 0, 5) + rec("ASSIGN", 0) + END, "ASSIGN with 1"),   # binary operator, one operand
    (rec("CON", 0, 5) + rec("CON", 0, 5) + rec("EXPR", 1) + END, "EXPR with 2"),
    (bytes([107, 0xfe, 0, 0]) + END, "unknown operator 107"),       # PTOI1 or ZRSH: internal to c1
    (rec("CON", 0, 5) + rec("SIZEOF", 0) + rec("EXPR", 1) + END, "unknown operator 91"),
    (rec("SYMDEF", tail=b"_main"), "text without end"),
    (rec("CON", 0)[:-1], "end of file"),
])
def test_errors(data, message):
    with pytest.raises(ircode.FormatError, match=message):
        ircode.decode(data)


def test_operator_numbers_of_both_passes_agree():
    """every number c0 can write means the same in c1"""
    c0 = ircode.defines(os.path.join(tc.CCOM, "c0.h"))
    c1 = ircode.defines(os.path.join(tc.CCOM, "c1.h"))
    names = [n for n in list(ircode.NUMBER) + list(ircode.OPERATOR.values()) if n in c0 and n in c1]
    assert len(names) > 80
    # NULLOP is internal to c0; it writes XNULLOP, which c1 calls NULLOP
    assert {n: (c0[n], c1[n]) for n in names if c0[n] != c1[n]} == {"NULLOP": (29, 218)}
    assert c0["XNULLOP"] == c1["NULLOP"]


def test_binary_flag_of_both_passes_agrees():
    """c1 takes two trees from its stack exactly for the operators for which c0 wrote two"""
    c0 = ircode.opdope(os.path.join(tc.CCOM, "c05.c"))
    c1 = ircode.opdope(os.path.join(tc.CCOM, "c13.c"))
    number = {v: k for k, v in ircode.OPERATOR.items()}
    own = set(ircode.SPECIAL) | ircode.NEVER_WRITTEN        # read by c1 with code of their own, or not at all
    differ = {n for n, k in number.items() if n not in own and k < len(c0) and k < len(c1)
              and (c0[k] ^ c1[k]) & ircode.BINARY}
    assert differ == set(), {n: (oct(c0[number[n]]), oct(c1[number[n]])) for n in differ}


@pytest.mark.system
@pytest.mark.parametrize("path", [os.path.join(tc.CCOM, m) for m in tc.C0_MODULES]
                         + sorted(set(glob.glob(os.path.join(tc.CCOM, "TEST", "tst*.c")))
                                  - {os.path.join(tc.CCOM, "TEST", "tst_lgm.c")}),     # wrong on purpose
                         ids=os.path.basename)
def test_real_output(stage1, tmp_path, path):
    r = tc.compile(path, str(tmp_path), stage1, stop="c0", includes=[tc.CCOM])
    code, strings = (ircode.decode(d) for d in c0util.code(r))
    assert any(x[0] in ("RLABEL", "NLABEL") for x in code)          # c05.c has only data, no function
    assert {x[0] for x in strings} <= {"LABEL", "BDATA", "EOFC"}
    assert any(x[0] == "SAVE" for x in code) or not any(x[0] == "RETRN" for x in code)
