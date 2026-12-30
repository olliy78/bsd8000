"""tools/gide211.py on the host (plan M3.5): the sectors of a drive inside a GIDE image, the mark of the U880 in sector 1
and the patch block of M8KBOOT."""
import pytest

import gide211

SIZE = gide211.lba(7, gide211.HD_SECTORS - 1) * 512 + 512


def test_lba():
    """63 sectors per track of which 32 are used, 16 heads; the drive is the head (mutoscpa PL_HD, CP/A GIDE BIOS)"""
    assert gide211.lba(0, 0) == 0
    assert gide211.lba(1, 0) == 63
    assert gide211.lba(1, 31) == 63 + 31
    assert gide211.lba(1, 32) == 16 * 63 + 63
    assert gide211.lba(3, 100) == (3 * 16 + 3) * 63 + 4


def test_write_and_read_back():
    image = bytearray(SIZE)
    data = bytes(range(256)) * 80                   # 40 sectors
    gide211.write(image, 4, data, root_mark=False)
    gide211.write(image, 5, data[::-1], first=100, root_mark=False)
    assert gide211.read(image, 4, count=40) == data
    assert gide211.read(image, 5, first=100, count=40) == data[::-1]
    assert gide211.read(image, 6, count=40) == bytes(40 * 512)


def test_mark_in_sector_1():
    image = bytearray(SIZE)
    gide211.write(image, 4, b"\xff" * 2048)
    got = gide211.read(image, 4, count=4)
    assert got[:512] == b"\xff" * 512 and got[1024:] == b"\xff" * 1024
    assert got[512:520] == b"\x00\x02\x00\x00\x00\x03\x00\x00" and got[520:1024] == bytes(504)


@pytest.mark.parametrize("unit,first,sectors", [(3, 0, 1), (8, 0, 1), (4, gide211.HD_SECTORS - 1, 2)])
def test_bad_place(unit, first, sectors):
    with pytest.raises(ValueError):
        gide211.write(bytearray(SIZE), unit, bytes(sectors * 512), first=first)


def block():
    """a patch block as M8KBOOT.COM has one"""
    b = bytearray(128)
    b[:8] = b"M8KCFG\x01\x33"
    b[52:60] = b"\x05" * 8
    return bytes(128) + bytes(b) + b"code"


def test_patch_m8kboot():
    out = gide211.patch_m8kboot(block(), "C", units=[4, 5])
    b = out[128:256]
    assert out[:128] == bytes(128) and out[256:] == b"code"
    assert b[35] == 1 and b[60] == 4
    assert list(b[52:56]) == [3, 4, 0, 0]           # D: and E: for the heads 1 and 2 behind C:
    assert list(b[56:60]) == [4, 4, 0, 0]
    assert sum(b) % 256 == 0


def test_patch_without_a_block():
    with pytest.raises(ValueError):
        gide211.patch_m8kboot(bytes(256), "C")
