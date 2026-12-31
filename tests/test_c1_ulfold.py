"""c1 folds constant `/`, `%` and `>>` of unsigned long (plan M4.5): without it a static initializer such as
`int m = (int)(0x80000000>>16);` of stty.c is "Illegal initialization".  Every value is compared with Python's."""
import re

import pytest

import tc

# name -> (C expression, value)
CASES = {
    "shr16": ("0x80000000>>16", 0x8000),
    "shr31": ("0x80000000>>31", 1),
    "shr1": ("0xfedcba98>>1", 0x7f6e5d4c),
    "shr0": ("0xfedcba98>>0", 0xfedcba98),
    "div": ("0xfffffffe/10", 0xfffffffe // 10),
    "divbig": ("0xffffffff/0x80000001", 1),
    "divhalf": ("0x80000000/0x80000000", 1),
    "divsmall": ("7/0x80000000", 0),
    "mod": ("0xfffffffe%10", 0xfffffffe % 10),
    "modbig": ("0xffffffff%0x80000001", 0xffffffff - 0x80000001),
    "cast": ("(unsigned long)0x80000000>>4", 0x08000000),
}


def values(tools, tmp_path, cases):
    """the values that the static initializers of `cases` get"""
    source = tmp_path / "f.c"
    source.write_text("".join("unsigned long v%d = %s;\n" % (k, e) for k, (e, _) in enumerate(cases)))
    text = open(tc.compile(str(source), str(tmp_path), tools, stop="s", cache=None).path).read()
    words = [int(v, 16) for v in re.findall(r"(?m)^\s*LV\s+%([0-9a-fA-F]+)", text)]
    return words


def test_unsigned_long_constants_are_folded(c1tools, tmp_path):
    assert values(c1tools, tmp_path, list(CASES.values())) == [v for _, v in CASES.values()]


def test_stty_form(c1tools, tmp_path):
    source = tmp_path / "s.c"
    source.write_text("struct m { char *s; int a, b; };\n"
                      "struct m modes[] = { \"noflsh\", (int)(0x80000000>>16), 0 };\n")
    tc.compile(str(source), str(tmp_path), c1tools, stop="o", cache=None)


def test_division_by_zero_is_still_reported(c1tools, tmp_path):
    source = tmp_path / "z.c"
    source.write_text("unsigned long v = 0x80000000/0L;\n")
    with pytest.raises(tc.ToolError) as e:
        tc.compile(str(source), str(tmp_path), c1tools, stop="o", cache=None)
    assert "Divide Check" in e.value.output, e.value.output
