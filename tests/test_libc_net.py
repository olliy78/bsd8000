"""The inet functions of the libc of 2.11BSD (plan M1.6) against the host; htons and htonl do nothing on the big endian
Z8001."""
import pytest

import libcutil

pytestmark = pytest.mark.system


def work(tmp_path):
    d = tmp_path / "w"
    d.mkdir(exist_ok=True)
    return d


def test_inet(tmp_path):
    lib = libcutil.Libc(tmp_path)
    source = libcutil.text("net.c")
    want = libcutil.host(source, tmp_path / "host", flags=["-DHOSTTEST"]).splitlines()
    path = lib.program("inet", {"net.c": source})
    got = libcutil.output(path, work(tmp_path)).splitlines()
    assert got[-2] == "order 1 1 1 1" and got[-1] == "end"
    differ = [(a, b) for a, b in zip(got[:-2], want[:-2]) if a != b]
    assert not differ and len(got) == len(want), differ


def test_counter(tmp_path):
    """htonl that swaps, as on the PDP-11"""
    lib = libcutil.Libc(tmp_path, edits={"z8001/net/htonl.c": [("long\nhtonl(x)\nlong x;\n{\n\treturn (x);", "long\nhtonl(x)\nlong x;\n{\n\treturn ((x << 16) | (x >> 16));")]})
    path = lib.program("inet", {"net.c": libcutil.text("net.c")})
    assert "order 1 1 1 1" not in libcutil.output(path, work(tmp_path))
