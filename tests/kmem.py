"""The kernel with a disk in memory (tests only): root file system and swap area in the upper 2 MB of the 4 MB board,
so that main() mounts the root, starts process 1 and exec()s a test program as /etc/init (plan M3.4).  The driver is
tests/data/kernel/md.c, put in the place of z8001/md.c through the `edits` of kbuild; the variant gives the core map
the lower 2 MB only."""
import os
import re

import aout
import env
import fs211
import kboot
import kbuild

DRIVER = os.path.join(env.ROOT, "tests", "data", "kernel", "md.c")
ROOT_AT = 0x200000
ROOT_BLOCKS = 1024
EM = "em1024+mapper+4m"
# what the other modules use of md.c besides the entries of the test driver
REST = """
mdintr() {}
mdrw(dev, uio, flag) dev_t dev; struct uio *uio; int flag; { return (rawrw(dev, uio, flag)); }
initdisklabels() { return (0); }
disklabelalloc() { panic("disklabelalloc"); }
"""


def edits(pages=512, nswap=1984, extra=None):
    """the kernel variant: `pages` of memory for the core map (at most 512), `nswap` sectors of swap"""
    with open(DRIVER, encoding="ascii") as f:
        driver = f.read()
    with open(os.path.join(env.ROOT, "usr", "src", "sys", "z8001", "md.c"), encoding="ascii") as f:
        real = f.read()
    out = {"sys/z8001/md.c": [(real, '#include "param.h"\n#define NSWAP %d\n%s%s' % (nswap, driver, REST))],
           "sys/z8001/machdep2.c": [("physmem = n > MAXCLICKS ? MAXCLICKS : n;",
                                     "physmem = %d * 64;" % pages)]}
    for name, changes in (extra or {}).items():
        out[name] = out.get(name, []) + changes
    return out


def kernel(directory, tools, **kw):
    """-> (boot, unix) of the variant built below `directory`"""
    d = str(directory)
    kbuild.build(d, tools, edits=edits(**kw))
    return os.path.join(d, "boot"), os.path.join(d, "unix")


def symbol(unix, name):
    """the value of the data symbol `name` of the kernel, as hex digits"""
    with open(unix, "rb") as f:
        o = aout.read(f.read())
    return "%x" % next(s.value for s in o.symbols if s.name == name and s.type & aout.N_TYPE != aout.N_TEXT)


def root_image(path, files, tests, blocks=ROOT_BLOCKS):
    """make the root file system: `files` {path in it: host path or bytes}, `tests` [(name, argv)] for /etc/init"""
    fs = fs211.FileSystem.mkfs(path, blocks, inodes=512)
    for d in ("/etc", "/dev", "/tmp", "/out", "/bin"):
        fs.mkdir(d, 0o777)
    for name, major, minor in (("console", 0, 0), ("mem", 1, 0), ("kmem", 1, 1), ("null", 1, 2), ("zero", 1, 3),
                               ("tty", 9, 0)):
        fs.mknod("/dev/" + name, "c", major, minor, 0o666)
    for name, data in files.items():
        if not isinstance(data, bytes):
            with open(data, "rb") as f:
                data = f.read()
        fs.create(name, data, 0o755)
    fs.create("/etc/tests", "".join("%s %s\n" % (n, " ".join(a)) for n, a in tests).encode("ascii"))
    fs.close()


class Result:
    def __init__(self, log, image):
        self.log = log
        self.screens = kboot.screens(log)
        self.screen = kboot.screen(log)
        self.image = image

    def file(self, path):
        with fs211.FileSystem.open(self.image) as fs:
            return fs.read(path).decode("latin-1")


def run(directory, built, files, tests=(), after=None, timeout=600, wait=3000000000):
    """boot `built` with a root of `files`; `after`: debugger commands in the place of waiting for the end of
    /etc/init -> Result, whose image is the root file system as the run left it"""
    os.makedirs(str(directory), exist_ok=True)
    image = os.path.join(str(directory), "root.img")
    root_image(image, files, tests)
    out = os.path.join(str(directory), "root.out")
    r = kboot.Run(directory, built[0], built[1])
    if after is None:
        after = ['gscreen "init: done" %d' % wait, "screen"]
    # Not with the other loads: the program of the U880 (mutoscpa, INIT_NSEG) tries the size of the memory when it
    # starts and writes into the word EBA8 of the segments, that of physical 20EBA8 among them.  The disk comes
    # when the kernel has said its name; startup() then clears the memory below it for a long time.
    first = ['gscreen "2.11 BSD UNIX" 300000000', "load %s em:%X" % (image, ROOT_AT)]
    log = r.run(first + list(after) + ["save %s em:%X %d" % (out, ROOT_AT, ROOT_BLOCKS * 1024)], em=EM,
                timeout=timeout)
    return Result(log, out)
