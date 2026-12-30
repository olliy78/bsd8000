"""Root file system on the disk (plan M3.5 after M3.4): the boot program loads /unix, main() mounts the root on md4a and
execs /etc/init (tests/data/md/init.c), which uses the raw disk from user memory (physio).

The tests exist only when the memory management of M3.4 is in the tree (sys/z8001/mmu.c); before that the module has
none.  NOT RUN YET: written before the merge of M3.4."""
import os

import env

if os.path.exists(os.path.join(env.ROOT, "usr", "src", "sys", "z8001", "mmu.c")):
    import pytest

    import bootdisk
    import fs211
    import gide211
    import kboot
    import kbuild
    import libcutil
    import tc

    pytestmark = pytest.mark.system

    @pytest.fixture(scope="module")
    def screen(c1tools, tmp_path_factory):
        d = tmp_path_factory.mktemp("mdroot")
        tools = tc.build_toolchain(str(d / "chain"), stages=2).tools
        kbuild.build(str(d / "k"), tools)
        init = libcutil.Libc(str(d / "lib")).program("init", [os.path.join(env.ROOT, "tests", "data", "md", "init.c")])
        path = str(d / "root.fs")
        with fs211.FileSystem.mkfs(path, bootdisk.ROOT_BLOCKS, inodes=256) as fs:
            for name in ("/etc", "/dev", "/tmp"):
                fs.mkdir(name, 0o755)
            for name, kind, major, minor in (("console", "c", 0, 0), ("md4b", "b", 5, 33), ("rmd4b", "c", 14, 33)):
                fs.mknod("/dev/" + name, kind, major, minor, 0o600)
            for name, source in (("/unix", str(d / "k" / "unix")), ("/etc/init", init)):
                with open(str(source), "rb") as f:
                    fs.create(name, f.read(), 0o755)
        with open(path, "rb") as f:
            disk = bootdisk.Disk(d / "machine", str(d / "k" / "boot"), f.read())
        return kboot.screen(disk.run(('gscreen "md init: done" 900000000', "screen"), timeout=900))

    def test_root_is_mounted_and_init_runs(screen):
        assert "md init: start" in screen and "md init: done" in screen, screen

    @pytest.mark.parametrize("name", ["open raw", "raw sector", "raw 16 KB", "odd address", "odd offset",
                                      "part of a sector", "end of partition", "open block", "block 5000 bytes"])
    def test_disk_from_user_memory(screen, name):
        assert "ok %s\n" % name in screen, screen
