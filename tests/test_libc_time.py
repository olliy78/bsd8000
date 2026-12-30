"""Time functions of the libc of 2.11BSD with time zone files (plan M1.6), against the host's with the same TZ.  The
zone files of the host are mounted at /usr/share/zoneinfo (PL500 reads the version 1 part of a TZif file)."""
import os

import pytest

import libcutil

pytestmark = pytest.mark.system
ZONES = "/usr/share/zoneinfo"


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


@pytest.fixture(scope="module")
def program(lib):
    return lib.program("time", {"time.c": libcutil.text("time.c")})


def reference(tmp_path, zone):
    source = libcutil.text("time.c")
    return libcutil.host(source, tmp_path / "host", flags=["-DHOSTTEST"], env={"TZ": zone, "LC_ALL": "C"})


def check(program, tmp_path, zone):
    want = reference(tmp_path, zone)
    work = tmp_path / "w"
    work.mkdir()
    status, got = libcutil.run(program, work, mounts={ZONES: ZONES}, options=["-e", "TZ=" + zone], timeout=200)
    assert status == 0, (status, got[-2000:])
    libcutil.same(got, want)


@pytest.mark.skipif(not os.path.isdir(ZONES), reason="no time zone files")
@pytest.mark.parametrize("zone", ["UTC", "Europe/Berlin", "America/New_York", "Asia/Kolkata"])
def test_zone(program, tmp_path, zone):
    check(program, tmp_path, zone)


@pytest.mark.skipif(not os.path.isdir(ZONES), reason="no time zone files")
def test_counter(tmp_path):
    """a libc that does not add the offset of the zone"""
    bad = libcutil.Libc(tmp_path / "libc", edits={"gen/ctime.c": [("tmp = offtime(&t, ttisp->tt_gmtoff);",
                                                                   "tmp = offtime(&t, 0L);")]})
    path = bad.program("time", {"time.c": libcutil.text("time.c")})
    with pytest.raises(AssertionError):
        check(path, tmp_path, "Europe/Berlin")
