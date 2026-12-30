"""stdio on files and assorted functions of the libc of 2.11BSD (plan M1.6), against the host."""
import pytest

import libcutil

pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


def against_host(lib, tmp_path, name, host_flags=(), opt=True):
    source = libcutil.text(name + ".c")
    host = tmp_path / "host"
    want = libcutil.host(source, host, flags=host_flags)
    path = lib.program(name, {name + ".c": source}, opt=opt)
    work = tmp_path / "work"
    work.mkdir()
    status, got = libcutil.run(path, work, timeout=300)
    assert status == 0, (status, got[-2000:])
    libcutil.same(got, want)
    assert got.endswith("end\n")
    return got


def test_files(lib, tmp_path):
    against_host(lib, tmp_path, "stdio")


def test_assorted(lib, tmp_path):
    got = against_host(lib, tmp_path, "misc", host_flags=["-DHOSTTEST", "-lcrypt"])
    assert "malloc bad 0\n" in got


# ---- counter-checks

@pytest.mark.parametrize("name, source, edit, flags", [
    ("stdio", "stdio/ungetc.c", ("fp->_fops->_ub._size && __submore(fp))\n\t\t\treturn (EOF);\n\t\t*--fp->_p = c;",
                              "fp->_fops->_ub._size && __submore(fp))\n\t\t\treturn (EOF);\n\t\t*--fp->_p = c + 1;"), []),
    ("misc", "gen/calloc.c", ("bzero(p, size);", "bzero(p, size - 4);"), ["-DHOSTTEST", "-lcrypt"]),
    ("misc", "gen/crypt.c", ("for(i=0; i<25; i++)", "for(i=0; i<24; i++)"), ["-DHOSTTEST", "-lcrypt"]),
], ids=["ungetc", "calloc", "crypt"])
def test_counter(tmp_path, name, source, edit, flags):
    bad = libcutil.Libc(tmp_path / "libc", edits={source: [edit]})
    with pytest.raises(AssertionError):
        against_host(bad, tmp_path, name, flags)
