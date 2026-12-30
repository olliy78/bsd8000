"""The disk driver usr/src/sys/z8001/md.c on the host (plan M3.5): compiled with the flags of the kernel together with
disksort() of 2.11BSD and tests/md/mdtest.c, which plays the U880 (doc/mailbox.md, "Disks"), and run under m8krun with
16 bit arithmetic.  Block numbers, partitions, the split of a request into messages, queue order, errors and retries;
every property has a broken variant of md.c that the same scenario tells apart."""
import os
import shutil

import pytest

import env
import kbuild
import tc

pytestmark = pytest.mark.system

HERE = os.path.join(env.ROOT, "tests", "md")
READ, WRITE, GOOD, BAD = 1, 0, 1, 0xC0
ASIZE, BSIZE, HDSIZE = 11904, 4096, 16000
ENXIO, EIO, EINVAL, EROFS = 6, 5, 22, 30
ROOT = 4 * 8                    # minor of partition a of unit 4
SWAP, WHOLE = ROOT + 1, ROOT + 2
# the table: units 4 and 5 are GIDE drives, unit 2 a floppy of 608 sectors
TABLE = "T 4 4 16000 T 5 4 16000 T 2 1 608"


@pytest.fixture(scope="module")
def chain(c1tools, tmp_path_factory):
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")), stages=2).tools


@pytest.fixture(scope="module")
def builder(chain, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("md"))
    src = kbuild.stage_sources(d)
    return kbuild.Builder(src, kbuild.configure(src), chain)


def program(builder, name="mdtest", edits=()):
    """mdtest linked with md.c, changed by `edits` [(old, new)]"""
    md = os.path.join(builder.build, builder.kernel.sources["md.o"])
    with open(md) as f:
        original = f.read()
    text = original
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    test = os.path.join(builder.build, "mdtest.c")
    shutil.copy(os.path.join(HERE, "mdtest.c"), test)
    try:
        with open(md, "w") as f:
            f.write(text.replace("malloc(coremap,", "kmalloc(coremap,"))
        builder.compile(builder.kernel.sources["md.o"], "md.o")
    finally:
        with open(md, "w") as f:
            f.write(original)
    builder.compile(builder.kernel.sources["ufs_dsort.o"], "ufs_dsort.o")
    builder.compile("mdtest.c", "mdtest.o")
    out = os.path.join(builder.build, name)
    objects = [os.path.join(builder.build, o) for o in ("mdtest.o", "md.o", "ufs_dsort.o")]
    tc.link(objects, out, builder.tools, separate=False)
    return out


@pytest.fixture(scope="module")
def driver(builder):
    return program(builder)


class Run:
    def __init__(self, path, ops, table=TABLE):
        args = (table + " " + ops).split()
        status, text = tc.run_guest(path, args, os.path.dirname(path), abi="bsd")
        assert status == 0, text
        self.text = text
        lines = [line.split() for line in text.splitlines()]
        self.bounce = int(lines[0][1])
        self.lines = lines[1:-1]
        self.end = text.splitlines()[-1]

    def of(self, word):
        return [line[1:] for line in self.lines if line[0] == word]

    def msgs(self):
        """[(cmd, unit, dir, seg, addr, count, blkh, blk, stat)]"""
        return [tuple(int(x) for x in line) for line in self.of("msg")]

    def done(self):
        """[(buffer, error flag, resid, b_error)]"""
        return [tuple(int(x) for x in line) for line in self.of("done")]


def q(buf, minor, blkno, count, xmem=0, addr=0x2000, rw=READ):
    return "Q %d %d %d %d %d %d %d " % (buf, minor, blkno, count, xmem, addr, rw)


def msg(unit, rw, seg, addr, count, blk):
    return (0, unit, 0 if rw == READ else 1, seg, addr, count, 0, blk, 0)


# ------------------------------------------------------------------------------- one message: fields and partitions

@pytest.mark.parametrize("minor,blkno,sector", [(ROOT, 0, 0), (ROOT, 7, 7), (SWAP, 3, ASIZE + 3), (WHOLE, 9000, 9000),
                                               (5 * 8 + 1, BSIZE - 2, ASIZE + BSIZE - 2), (2 * 8, 100, 100)])
def test_message(driver, minor, blkno, sector):
    r = Run(driver, q(0, minor, blkno, 1024, xmem=3, addr=0x1200) + "I 1")
    assert r.msgs() == [msg(minor // 8, READ, 3, 0x1200, 1024, sector)]
    assert r.done() == [(0, 0, 0, 0)]
    assert r.end == "end active 0 level 0"


def test_write_and_count_rounded_to_records(driver):
    """a swap of an odd number of clicks: the message has a multiple of 128 bytes"""
    r = Run(driver, q(0, SWAP, 16, 20 * 64 + 64, xmem=1, addr=0x4000, rw=WRITE) + "I 1")
    assert r.msgs() == [msg(4, WRITE, 1, 0x4000, 1408, ASIZE + 16)]
    assert r.done() == [(0, 0, 0, 0)]


def test_long_request_in_pieces(driver):
    r = Run(driver, q(0, ROOT, 40, 9216, xmem=2, addr=0x1000) + "I 1 I 1 I 1")
    assert r.msgs() == [msg(4, READ, 2, 0x1000, 4096, 40), msg(4, READ, 2, 0x2000, 4096, 48),
                        msg(4, READ, 2, 0x3000, 1024, 56)]
    assert r.done() == [(0, 0, 0, 0)]


BOUNDARY = q(0, ROOT, 10, 8192, xmem=1, addr=0xE000 + 1024, rw=WRITE) + "I 1 I 1 I 1"


def test_split_at_64_kb(driver):
    r = Run(driver, BOUNDARY)
    assert r.msgs() == [msg(4, WRITE, 1, 0xE400, 4096, 10), msg(4, WRITE, 1, 0xF400, 3072, 18),
                        msg(4, WRITE, 2, 0x0000, 1024, 24)]
    for m in r.msgs():
        assert m[4] + m[5] <= 0x10000


@pytest.mark.parametrize("rw", [READ, WRITE])
def test_sector_across_64_kb_goes_through_the_bounce_buffer(driver, rw):
    """raw I/O of a user: the buffer begins 100 bytes before the boundary"""
    r = Run(driver, q(0, ROOT, 5, 1536, xmem=1, addr=0x10000 - 612, rw=rw) + "I 1 I 1 I 1")
    start = 0x20000 - 612
    assert [m[3:6] + (m[7],) for m in r.msgs()] == [(1, 0x10000 - 612, 512, 5), (0, r.bounce, 512, 6),
                                                    (2, 412, 512, 7)]
    copy = [tuple(int(x) for x in line) for line in r.of("copyv")]
    want = (start + 512, r.bounce, 512) if rw == WRITE else (r.bounce, start + 512, 512)
    assert copy == [want]
    assert r.done() == [(0, 0, 0, 0)]


# ------------------------------------------------------------------------------- the ends of a partition

def test_request_at_the_end(driver):
    """ASIZE - 1: one sector of two is left; at ASIZE end of file; behind it an error"""
    r = Run(driver, q(0, ROOT, ASIZE - 1, 1024, addr=0x3000) + "I 1 " + q(1, ROOT, ASIZE, 1024) + q(2, ROOT, ASIZE + 1, 512)
            + q(3, ROOT, -1, 512))
    assert r.msgs() == [msg(4, READ, 0, 0x3000, 512, ASIZE - 1)]
    assert r.done() == [(0, 0, 512, 0), (1, 0, 1024, 0), (2, 1, 0, EINVAL), (3, 1, 0, EINVAL)]


def test_short_last_block_of_swap(driver):
    r = Run(driver, q(0, SWAP, BSIZE - 3, 4096, xmem=1, addr=0, rw=WRITE) + "I 1")
    assert r.msgs() == [msg(4, WRITE, 1, 0, 1536, HDSIZE - 3)]
    assert r.done() == [(0, 0, 2560, 0)]


@pytest.mark.parametrize("minor,blkno,count,refused", [(ROOT, 1, 512, True), (ROOT, 0, 1024, True), (WHOLE, 1, 512, True),
                                                       (ROOT, 0, 512, False), (ROOT, 2, 512, False),
                                                       (SWAP, 1, 512, False)])
def test_sector_1_is_not_written(driver, minor, blkno, count, refused):
    """the mark that the U880 reads; reading it is allowed"""
    r = Run(driver, q(0, minor, blkno, count, rw=WRITE) + ("" if refused else "I 1 ") + q(1, minor, blkno, count) + "I 1")
    assert (r.done()[0] == (0, 1, 0, EROFS)) is refused
    assert len(r.msgs()) == (1 if refused else 2)


@pytest.mark.parametrize("minor", [0, 3 * 8, 4 * 8 + 3, 6 * 8, 2 * 8 + 1, 8 * 8])
def test_no_such_unit_or_partition(driver, minor):
    r = Run(driver, "O %d 0 S %d " % (minor, minor) + q(0, minor, 0, 512))
    assert r.of("open") == [[str(ENXIO)]] and r.of("size") == [["-1"]]
    assert r.done() == [(0, 1, 0, ENXIO)] and not r.msgs()


def test_without_a_unit_table(driver):
    r = Run(driver, "S 32", table="T 4 0 0")
    assert r.of("size") == [["-1"]]


def test_sizes_and_labels(driver):
    r = Run(driver, "O 32 0 O 33 1 S 32 S 33 S 34 S 16 S 18 G 33 G 32 L 32 0 L 32 1")
    assert r.of("open") == [["0"], ["0"]]
    assert [int(x[0]) for x in r.of("size")] == [ASIZE, BSIZE, HDSIZE, 608, 608]
    assert r.of("gpart") == [["0", str(BSIZE), str(ASIZE), "1"], ["0", str(ASIZE), "0", "5"]]
    assert r.of("label") == [["0", "0+%d" % ASIZE, "%d+%d" % (ASIZE, BSIZE), "0+%d" % HDSIZE], [str(EINVAL)]]


@pytest.mark.parametrize("offset,base,length,error", [(0, 0x1000, 1024, 0), (512, 0x1002, 512, 0), (100, 0x1000, 512, EINVAL),
                                                      (0, 0x1001, 512, EINVAL), (0, 0x1000, 700, EINVAL)])
def test_raw_transfers_are_whole_sectors(driver, offset, base, length, error):
    r = Run(driver, "W %d %d %d" % (offset, base, length))
    assert r.of("mdrw") == [[str(error)]]
    assert bool(r.of("rawrw")) is (error == 0)


# ------------------------------------------------------------------------------- queue, busy, errors

QUEUE = (q(0, ROOT, 1000, 1024) + q(1, ROOT, 3000, 1024) + q(2, ROOT, 2000, 1024) + q(3, 5 * 8, 2500, 1024)
         + "I 1 I 1 I 1 I 1")


def test_one_message_at_a_time_in_the_order_of_disksort(driver):
    r = Run(driver, QUEUE)
    assert [m[7] for m in r.msgs()] == [1000, 2000, 2500, 3000]
    assert [d[0] for d in r.done()] == [0, 2, 3, 1]
    # a message goes out only after the one before is done
    words = [line[0] for line in r.lines]
    assert words == ["msg", "done", "msg", "done", "msg", "done", "msg", "done"]


def test_vector_without_a_finished_message(driver):
    r = Run(driver, "N " + q(0, ROOT, 3, 1024) + "N I 1 I 1 N")
    assert len(r.msgs()) == 1 and r.done() == [(0, 0, 0, 0)]


def test_error_is_retried(driver):
    r = Run(driver, q(0, ROOT, 3, 1024) + "I 192 I 2 I 1")
    assert r.msgs() == [msg(4, READ, 0, 0x2000, 1024, 3)] * 3
    assert r.done() == [(0, 0, 0, 0)] and not r.of("harderr")


def test_giving_up(driver):
    """after ten retries EIO, and the queue goes on; the count of retries starts again for the next request"""
    r = Run(driver, q(0, ROOT, 100, 8192, addr=0) + q(1, ROOT, 200, 1024) + "I 1 " + "I 192 " * 11 + "I 192 " * 10 + "I 1")
    assert r.done() == [(0, 1, 4096, EIO), (1, 0, 0, 0)]
    assert r.of("harderr") == [["md", "32"]] and r.of("log") == [["status", "c0"]]
    assert [m[7] for m in r.msgs()] == [100] + [108] * 11 + [200] * 11


# ------------------------------------------------------------------------------- counter-checks

BROKEN = {
    "no split at 64 KB": ([("if (room != 0 && cnt > room) {", "if (0) {")], BOUNDARY, test_split_at_64_kb),
    "no partition offset": ([("sn = bp->b_blkno + md_dk[dkunit(bp->b_dev)].dk_parts[dkpart(bp->b_dev)].p_offset +",
                              "sn = bp->b_blkno +")], None, lambda d: test_message(d, SWAP, 3, ASIZE + 3)),
    "not shortened at the end": ([("return ((u_int)left * MD_SECTOR);", "return (bp->b_bcount);")], None,
                                 test_request_at_the_end),
    "two messages at a time": ([("if (mdtab.b_active == 0)\n", "")], None,
                               test_one_message_at_a_time_in_the_order_of_disksort),
    "no queue order": ([("disksort(&mdtab, bp);", "bp->av_forw = NULL; if (mdtab.b_actf == NULL) mdtab.b_actf = bp;"
                         " else mdtab.b_actl->av_forw = bp; mdtab.b_actl = bp;")], None,
                       test_one_message_at_a_time_in_the_order_of_disksort),
    "no retry": ([("if (++mdtab.b_errcnt <= MD_RETRY) {", "if (0) {")], None, test_error_is_retried),
    "retries without end": ([("if (++mdtab.b_errcnt <= MD_RETRY) {", "if (1) {")], None, test_giving_up),
    "sector 1 written": ([("bp->b_error = EROFS;\n\t\tgoto bad;", "")], None,
                         lambda d: test_sector_1_is_not_written(d, ROOT, 1, 512, True)),
    "count not rounded": ([("cnt = (n + 127) & ~127;\n\tmdbounced", "cnt = n;\n\tmdbounced")], None,
                          test_write_and_count_rounded_to_records),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_counter(builder, name):
    edits, _, check = BROKEN[name]
    broken = program(builder, "broken", edits)
    with pytest.raises(AssertionError):
        check(broken)
