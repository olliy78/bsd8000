"""Floating point of the libc of 2.11BSD (plan M1.6): atof (also the one c1 converts constants with), frexp, ldexp,
modf, fabs, ecvt, fcvt and gcvt, bit for bit or digit for digit as the host."""
import re

import pytest

import libcutil
import tc

pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


def check(lib, tmp_path):
    source = libcutil.text("num.c")
    want = libcutil.host(source, tmp_path / "host", flags=["-DHOSTTEST", "-ffp-contract=off"])
    path = lib.program("num", {"num.c": source})
    work = tmp_path / "w"
    work.mkdir()
    status, got = libcutil.run(path, work, timeout=200)
    assert status == 0, (status, got[-2000:])
    # PL500's gcvt writes no 0 in front of the point
    want = re.sub(r"(?m)^(g \d+ -?)0\.", r"\1.", want)
    # ... and a point in front of the exponent of a single digit
    want = re.sub(r"(?m)^(g \d+ -?\d)e", r"\1.e", want)
    libcutil.same(got, want)
    assert want.endswith("end\n") and len(want.splitlines()) > 500


def test_numbers(lib, tmp_path):
    check(lib, tmp_path)


CONSTANTS = ["1.7976931348623157e308", "2.2250738585072014e-308", "1e308", "1e200", "1e100", "1e38", "1e-300",
             "3.14159265358979", "123456789012345678.", "0.1", "72057594037927936.", "9007199254740993.",
             "4.4501477170144023e-308", "6.02214076e23"]


def test_constants_of_the_compiler(lib, tmp_path):
    """c1 converts floating constants with atof: with the one of the seed libc 1.7976931348623157e308 trapped (SIGFPE)
    and 1e308 was some units off"""
    source = "#include <stdio.h>\n" + "".join("double v%d = %s;\n" % (i, c) for i, c in enumerate(CONSTANTS)) + """
void
bits(d)
double d;
{
	union { double d; unsigned char c[8]; } u;
	int i;

	u.d = d;
	for (i = 0; i < 8; i++)
		printf("%02x", u.c[i]);
	printf("\\n");
}
int
main()
{
""" + "".join("\tbits(v%d);\n\tbits(%s);\n" % (i, c) for i, c in enumerate(CONSTANTS)) + "\treturn (0);\n}\n"
    path = lib.program("const", {"const.c": source}, opt=False)
    import struct
    want = "".join("%s\n%s\n" % ((struct.pack(">d", float(c.rstrip("."))).hex(),) * 2) for c in CONSTANTS)
    libcutil.same(libcutil.output(path, tmp_path), want)


@pytest.mark.parametrize("source, edit", [
    ("z8001/gen/atof.c", ("if (c && (sticky || (n[0] & 1))) {", "if (c) {")),
    ("z8001/gen/ldexp.c", ("\te += n;\n", "\te += n + (n > 3);\n")),
], ids=["atof", "ldexp"])
def test_counter(tmp_path, source, edit):
    bad = libcutil.Libc(tmp_path / "libc", edits={source: [edit]})
    with pytest.raises(AssertionError):
        check(bad, tmp_path)
