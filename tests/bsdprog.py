"""Shared by tests/test_bsd_*.py: the builder of the programs, one per test session and process."""
import pytest

import bsdutil

OVERLAYS = {"ovm": [["ova"], ["ovb"]]}      # programs with overlays: main module -> the modules of each


@pytest.fixture(scope="module")
def build(c1tools, tmp_path_factory):
    """name -> path of the program built from tests/data/bsd/name.c"""
    builder = bsdutil.Builder(tmp_path_factory.mktemp("bsd"))
    built = {}

    def program(name):
        if name not in built:
            built[name] = builder.overlaid(name, [name], OVERLAYS[name]) if name in OVERLAYS else builder.program(name)
        return built[name]

    return program


def check(build, tmp_path, name, **kw):
    """the program prints what tests/data/bsd/name.out says and ends with 0"""
    r = bsdutil.run(build(name), tmp_path, **kw)
    assert r.stdout.decode("latin-1").splitlines() == bsdutil.expected(name).decode("latin-1").splitlines()
    assert r.returncode == 0
