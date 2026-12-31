"""The kernel on its own disk (plan M3.4 and M3.5): the boot program loads /unix, main() mounts the root on md4a and
/etc/init (tests/data/kernel/init.c) runs programs from it: those of M3.4, tests/data/md/disk.c (file system, raw
transfers from user memory, ends of a partition, /dev/mem, errors of the U880) and, with little memory, more processes
than memory holds, swapped on md4b.  The images are checked with fs211.py afterwards."""
import os

import pytest

import bootdisk
import env
import fs211
import gide211
import kboot
import kbuild
import kmem
import libcutil
import tc
import test_kernel_measure
import test_kernel_memory

pytestmark = pytest.mark.system

DATA = os.path.join(env.ROOT, "tests", "data", "kernel")
MD = os.path.join(env.ROOT, "tests", "data", "md")
# the variant: counters and switches that the test programs and the test read; the driver is otherwise unchanged
PROBE = {"sys/z8001/md.c": [
    ("int\tmdbounce[MD_SECTOR / 2];", "int\tmdbounce[MD_SECTOR / 2];\nlong\tmdnbounce[2];\nint\tmdfail;\nlong\tmdscratch;"),
    ("mdbounced = 1;\n", "mdbounced = 1;\n\t\t\tmdnbounce[(bp->b_flags & B_READ) != 0]++;\n"),
    ("mdmsg.mb_unit = dkunit(bp->b_dev);",
     "mdmsg.mb_unit = mdfail && dkunit(bp->b_dev) >= 5 ? 7 : dkunit(bp->b_dev);")]}
NODES = [("md4a", "b", 5, 32), ("md4b", "b", 5, 33), ("md5c", "b", 5, 42), ("md6a", "b", 5, 48),
         ("rmd4b", "c", 14, 33), ("rmd5c", "c", 14, 42)]
BLOCKS = 4096           # 4 MB of partition a: the programs of M3.4 and the files of disk.c
EM = {"1mb": "em1024+mapper", "4mb": "em1024+mapper+4m"}


class Built:
    def __init__(self, directory):
        self.dir = str(directory)
        self.tools = tc.build_toolchain(os.path.join(self.dir, "chain"), stages=2).tools
        self.lib = libcutil.Libc(os.path.join(self.dir, "lib"))
        self.init = self.lib.program("init", [DATA + "/init.c"])
        # every program of tests/test_kernel_memory.py, and the one that swaps
        self.programs = test_kernel_memory.programs(self)
        self.programs["many"] = self.lib.program("many", [DATA + "/many.c"], includes=[DATA])
        self.programs["disk"] = self.lib.program("disk", [MD + "/disk.c"], includes=[DATA])

    def kernel(self, name, edits):
        """-> (boot, unix)"""
        d = os.path.join(self.dir, name)
        kbuild.build(d, self.tools, edits=edits)
        return os.path.join(d, "boot"), os.path.join(d, "unix")


@pytest.fixture(scope="module")
def built(c1tools, tmp_path_factory):
    return Built(tmp_path_factory.mktemp("mdroot"))


def symbol(unix, name):
    return int(kmem.symbol(unix, name), 16)


def root_image(path, unix, built, programs, tests):
    """the root of kmem.py with /unix, the nodes of the disks and `programs` {name in /bin: path on the host}"""
    files = {"/etc/init": built.init, "/unix": unix}
    files.update({"/bin/" + n: p for n, p in programs.items()})
    kmem.root_image(path, files, tests, blocks=BLOCKS)
    with fs211.FileSystem.open(path, writable=True) as fs:
        fs.mkdir("/mnt", 0o755)
        for name, kind, major, minor in NODES:
            fs.mknod("/dev/" + name, kind, major, minor, 0o600)
    with open(path, "rb") as f:
        return f.read()


def other_image(path):
    """the file system of unit 6: /big of 96 KB in blocks of 8 KB with patterns as disk.c makes them"""
    data = b"".join(bytes((i * 7 + (i >> 8) + seed) & 255 for i in range(8192)) for seed in range(12))
    with fs211.FileSystem.mkfs(path, 1024, inodes=64) as fs:
        fs.create("/big", data, 0o644)
    with open(path, "rb") as f:
        return f.read()


class Result:
    def __init__(self, directory, disk, log):
        self.log = log
        self.screen = kboot.screen(log)
        self.platte = gide211.load(disk.platte)
        self.images = {}
        for unit in (4, 6):
            path = os.path.join(str(directory), "after%d.img" % unit)
            with open(path, "wb") as f:
                f.write(gide211.read(self.platte, unit, count=BLOCKS * 2))
            self.images[unit] = path

    def file(self, path, unit=4):
        with fs211.FileSystem.open(self.images[unit]) as fs:
            return fs.read(path)

    def damage(self, unit=4):
        with fs211.FileSystem.open(self.images[unit]) as fs:
            return fs.check()

    def output(self, name):
        """the lines of /out/NAME of a program that ended with status 0"""
        status = self.file("/out/status").decode("latin-1")
        assert "%s 0000\n" % name in status, (status, self.screen)
        return self.file("/out/" + name).decode("latin-1").splitlines()


def boot(directory, kernel, root, em="em1024+mapper", more=None, dumps=(), wait=3000000000):
    disk = bootdisk.Disk(os.path.join(str(directory), "machine"), kernel[0], root, more=more)
    # sync() only starts the writes: the machine runs on for a while before its disk is read
    after = ['gscreen "init: done" %d' % wait, "g 30000000", "screen"] + ["d em:%X %d" % d for d in dumps]
    return Result(directory, disk, disk.run(after, em=em, timeout=1800))


# ------------------------------------------------------------------- the programs on the disk, 1 MB and 4 MB

PROGRAMS = ["fs", "raw", "eio", "kmem"]
# the programs of M3.4 and their arguments, as tests/test_kernel_memory.py runs them
MEMORY = [("proc", []), ("efault", []), ("exec", []), ("mem", []), ("mem410", ["ro"]), ("ovl430", []), ("ovl431", [])]


def run_all(directory, built, edits, em="em1024+mapper", words=()):
    """`words`: data symbols of 2 bytes whose value is returned in r.words"""
    k = built.kernel(os.path.join(str(directory), "k"), edits)
    args = {"fs": ["fs"], "raw": ["raw"], "eio": ["eio", "%x" % symbol(k[1], "_mdfail")],
            "kmem": ["kmem", "%x" % symbol(k[1], "_mdscratch")]}
    # init.c runs a file of /bin by its name: one name a mode of disk
    programs = dict(built.programs)
    programs.update({m: built.programs["disk"] for m in PROGRAMS})
    path = os.path.join(str(directory), "root.img")
    # the last program must not call sync(): sync() of PL500 skips a file system without a new allocation since the last
    # one (fs_fmod, ufs_subr.c), so the line that init appends to /out/status after such a program stays in memory
    tests = [(m, args[m]) for m in PROGRAMS] + MEMORY
    root = root_image(path, k[1], built, programs, tests)
    more = {5: bytes(512), 6: other_image(os.path.join(str(directory), "other.img"))}
    counters = symbol(k[1], "_mdnbounce")
    r = boot(directory, k, root, em=em, more=more, dumps=[(counters, 8)] + [(symbol(k[1], w), 2) for w in words])
    r.words = [int("".join(r.log.split("em:%05X " % symbol(k[1], w))[-1].split()[:2]), 16) for w in words]
    found = r.log.split("em:%05X " % counters)[-1].split()[:8]
    r.bounces = (int("".join(found[:4]), 16), int("".join(found[4:]), 16))    # writes, reads
    return r


@pytest.fixture(scope="module", params=sorted(EM))
def run(request, built, tmp_path_factory):
    return run_all(tmp_path_factory.mktemp("run" + request.param), built, PROBE, em=EM[request.param])


def test_root_is_mounted_and_init_runs(run):
    assert "init: start" in run.screen and "init: done" in run.screen, run.screen
    assert "panic" not in run.screen, run.screen


def all_ok(lines):
    assert lines and not [line for line in lines if not line.startswith("ok ")], lines
    return [line[3:] for line in lines]


@pytest.mark.parametrize("name", [n for n, _ in MEMORY])
def test_programs_of_the_memory_management_from_the_disk(run, name):
    """fork, exec of every format, EFAULT, brk and stack, overlays; what they print is checked in detail by
    tests/test_kernel_memory.py on the memory disk"""
    out = run.output(name)
    assert out and not [line for line in out if line.startswith("FAIL")], out


def test_file_system(run):
    assert all_ok(run.output("fs")) == ["write 192 KB into a file", "read it back"]
    want = b"".join(bytes((i * 7 + (i >> 8) + seed) & 255 for i in range(8192)) for seed in range(24))
    assert run.file("/tmp/big") == want


RAW = ["open raw", "raw aligned", "raw unaligned", "raw over a page boundary", "raw from six processes",
       "read over the end", "read behind the end", "write over the end", "write of sector 1", "write over sector 1",
       "read of sector 1", "odd address", "part of a sector", "odd offset", "open block", "block 5000 bytes"]


def scratch(run, sector, count):
    return gide211.read(run.platte, 5, first=sector, count=count)


def pattern(seed, n):
    return bytes((i * 7 + (i >> 8) + seed) & 255 for i in range(n))


def check_raw(run):
    assert all_ok(run.output("raw")) == RAW
    for i in range(6):
        assert scratch(run, 1000 + i * 64, 48) == pattern(i, 24576), "process %d" % i


def test_raw_from_user_memory(run):
    check_raw(run)
    assert scratch(run, 8, 32) == pattern(1, 16384) and scratch(run, 100, 16) == pattern(2, 8192)
    assert scratch(run, 15999, 1) == pattern(4, 512)
    assert scratch(run, 1, 1) == b"\xe5" * 512          # never written: the empty drive of the emulator
    assert scratch(run, 3000, 9) [:4608] == pattern(5, 4608)


def test_sectors_across_64_kb_went_through_the_bounce_buffer(run):
    assert run.bounces[0] > 0 and run.bounces[1] > 0, run.bounces


def test_errors_under_a_mounted_file_system(run):
    assert all_ok(run.output("eio")) == ["mount", "read before", "set the switch", "EIO from the file system",
                                         "EIO from the raw disk", "set the switch",
                                         "read the whole file afterwards", "read the failed block", "umount"]
    assert "md6a: hard error" in run.screen or "hard error" in run.log


def test_dev_mem_and_kmem(run):
    assert all_ok(run.output("kmem")) == ["write /dev/kmem", "read it from /dev/mem", "write /dev/mem",
                                          "read it from /dev/kmem"]


def test_file_systems_are_clean(run):
    assert run.damage(4) == [] and run.damage(6) == []


def test_counter_a_read_that_is_not_copied_from_the_bounce_buffer(built, tmp_path):
    broken = dict(PROBE)
    broken["sys/z8001/md.c"] = PROBE["sys/z8001/md.c"] + [
        ("if (mdbounced && (bp->b_flags & B_READ)) {", "if (0) {")]
    with pytest.raises(AssertionError):
        check_raw(run_all(tmp_path, built, broken))


def test_stack_depth_with_the_disk(built, tmp_path):
    """the deepest kernel stack and return stack of all the programs above, with the interrupts of the real driver"""
    edits = {name: list(changes) for name, changes in PROBE.items()}
    for name, changes in test_kernel_measure.STACK.items():
        edits[name] = edits.get(name, []) + changes
    r = run_all(tmp_path, built, edits, words=["_stklow", "_krethi"])
    assert "init: done" in r.screen, r.screen
    low, high = r.words
    free = low - 0xF590
    entries = (high - 0xF490) // 4 + 1
    print("\nkernel stack: %d of %d bytes used, %d free; return stack: %d of 64 entries" %
          (0x10000 - low, 0x10000 - 0xF590, free, entries))
    assert free >= 256, "design.md section 5: a second page would be needed"
    assert 0 < entries < 64


def test_counter_the_page_number_of_physio_shifted_with_its_sign(built, tmp_path):
    """physio() of a buffer from 512 KB on: with a signed shift the upper bits of the page number are all set.  Only
    the 4 MB board shows it, the emulated 1 MB board repeats its memory there."""
    broken = dict(PROBE)
    broken["sys/sys/vm_swp.c"] = [("(((u_int)ts) >> 8)", "(ts >> 8)")]
    with pytest.raises(AssertionError):
        check_raw(run_all(tmp_path, built, broken, em=EM["4mb"]))


# ------------------------------------------------------------------- more processes than memory

PAGES = 96              # 384 KB, as tests/test_kernel_memfull.py


def test_swapping_on_md4b(built, tmp_path):
    k = built.kernel("full", {"sys/z8001/machdep2.c": [("physmem = n > MAXCLICKS ? MAXCLICKS : n;",
                                                        "physmem = %d * 64;" % PAGES)]})
    args = [kmem.symbol(k[1], "_coremap"), kmem.symbol(k[1], "_swapmap"), "7530", "14"]
    root = root_image(str(tmp_path / "root.img"), k[1], built, {"many": built.programs["many"]}, [("many", args)])
    r = boot(tmp_path, k, root)
    out = r.output("many")
    assert "panic" not in r.screen, r.screen
    assert out[0] == "processes 20, then 0", out
    assert int(out[1].split()[2]) > 0, "the swap area was not used: " + out[1]
    assert out[2:] == ["ok each process kept its own data", "ok as many the second time", "ok all memory is free again",
                       "ok all swap is free again"], out
    assert any(gide211.read(r.platte, 4, first=gide211.ASIZE, count=1024)), "nothing on md4b"
    assert r.damage(4) == []
