"""String, memory, conversion, sorting and ctype functions of the libc of 2.11BSD (plan M1.6): tests/data/libc/str.c on
random input, the output compared with that of the same program built by the host compiler."""
import pytest

import libcutil

pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


@pytest.fixture(scope="module")
def expected(tmp_path_factory):
    return libcutil.host(libcutil.text("str.c"), tmp_path_factory.mktemp("host"))


def check(lib, tmp_path, expected, name="str"):
    path = lib.program(name, {name + ".c": libcutil.text("str.c")})
    libcutil.same(libcutil.output(path, tmp_path, timeout=300), expected)


def test_strings(lib, expected, tmp_path):
    assert expected.endswith("end\n") and len(expected.splitlines()) > 3000
    check(lib, tmp_path, expected)


@pytest.mark.parametrize("source, edit", [
    ("gen/strncpy.c", ("while (++i < n)", "while (++i < n - 1)")),
    ("gen/strcmp.c", ("return(*s1 - *--s2);", "return(*--s2 - *s1);")),
    ("gen/bcopy.c", ("if (dst < src)", "if (dst != src)")),
    ("stdlib/strtol.c", ("cutlim = cutoff % (unsigned long)base;", "cutlim = 0;")),
    ("gen/qsort.c", ("if (qcmp(j, lo) > 0)", "if (qcmp(j, lo) < 0)")),
])
def test_counter(tmp_path, expected, source, edit):
    """each of these libraries has one fault, and the test sees it"""
    bad = libcutil.Libc(tmp_path / "libc", edits={source: [edit]})
    with pytest.raises(AssertionError):
        check(bad, tmp_path, expected)
