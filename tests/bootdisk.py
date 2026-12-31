"""Start the kernel from a GIDE disk on the emulated A5120.16 (plan M3.5): the GIDE CP/A system disk of the emulator
starts M8KBOOT (patched: unit 4 is the root on a GIDE drive, no operator mask), which loads our boot program in place of
MUTOS.SYS; the boot program reads /unix of the file system on unit 4.  Every run works on its own copies."""
import os
import shutil
import subprocess

import env
import fs211
import gide211
import kboot

FIRST = "C"             # CP/A letter of GIDE head 0 on the system disk of the emulator
ROOT_BLOCKS = gide211.ASIZE // 2
DONE = 'gscreen "halting" 600000000'


def emulator_disks():
    """-> (GIDE CP/A system disk, GIDE disk image) of the emulator project"""
    base = os.path.join(env.emulator(), "disks", "a5120_cpa_gide")
    found = [os.path.join(base, n) for n in ("a5120_cpa_gide_k7024_2fdd_8gide_system.hfe", "a5120_cpa_gide_platte_256M.img.gz")]
    for path in found:
        if not os.path.isfile(path):
            raise env.Missing("disk %s of the emulator project not found" % path)
    return found


def add_init(fs, init):
    """/etc/init of the tests with nothing to run: it says "init: done" (the root has /etc)"""
    fs.mkdir("/dev", 0o755)
    fs.mkdir("/out", 0o755)
    fs.mknod("/dev/console", "c", 0, 0, 0o600)
    fs.create("/etc/tests", b"", 0o644)
    with open(init, "rb") as f:
        fs.create("/etc/init", f.read(), 0o755)


def filesystem(path, unix=None, files=(), blocks=ROOT_BLOCKS, init=None):
    """a root file system: /unix (bytes or a host file, None for none) and `files` [(path, bytes)]"""
    with fs211.FileSystem.mkfs(path, blocks, inodes=256) as fs:
        fs.mkdir("/etc", 0o755)
        if init is not None:
            add_init(fs, init)
        if unix is not None:
            if not isinstance(unix, bytes):
                with open(unix, "rb") as f:
                    unix = f.read()
            fs.create("/unix", unix, 0o755)
        for name, data in files:
            fs.create(name, data, 0o755)
    with open(path, "rb") as f:
        return f.read()


class Disk:
    """one machine with a system disk and a GIDE image; `root` are the bytes of partition a of unit 4"""

    def __init__(self, directory, boot, root, more=None, mark=True):
        self.directory = os.path.abspath(str(directory))
        os.makedirs(self.directory, exist_ok=True)
        system, platte = emulator_disks()
        self.system = self.path("system.hfe")
        shutil.copyfile(system, self.system)
        image = gide211.load(platte)
        gide211.write(image, 4, root, root_mark=mark)
        for unit, data in (more or {}).items():
            gide211.write(image, unit, data, root_mark=False)
        self.platte = self.path("platte.img.gz")
        gide211.save(self.platte, image)
        with open(env.m8kboot(), "rb") as f:
            com = gide211.patch_m8kboot(f.read(), FIRST, units=[4] + sorted(more or {}))
        with open(boot, "rb") as f:
            raw = f.read()
        parts = kboot.aout.read(raw)
        for name, data in (("M8KBOOT.COM", com), ("MUTOS.SYS", parts.text + parts.data)):
            with open(self.path(name), "wb") as f:
                f.write(data)
        tool = env.disktool()
        subprocess.run([tool, "rm", self.system, "M8KBOOT.COM", "MUTOS.SYS"], capture_output=True)
        subprocess.run([tool, "put", self.system, self.path("M8KBOOT.COM"), self.path("MUTOS.SYS")], check=True,
                       capture_output=True)

    def path(self, name):
        return os.path.join(self.directory, name)

    def run(self, after=(DONE, "screen"), em="em1024+mapper", options=(), timeout=600):
        """`after`: debugger commands once M8KBOOT is started -> the log"""
        script = ['gscreen "A>" 300000000', "keys M8KBOOT\\r"] + list(after) + ["q"]
        with open(self.path("script"), "w") as f:
            f.write("\n".join(script) + "\n")
        command = [env.k1520dbg(), "--em", em, "--rw", "--laderom", "ul4", "--gide=0xD0", "--gide-image", self.platte,
                   "--laufwerke", "K5601,K5601", self.system, "-x", self.path("script")] + list(options)
        r = subprocess.run(command, cwd=self.directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, env=dict(os.environ, TMPDIR=self.directory))
        with open(self.path("log"), "wb") as f:
            f.write(r.stdout)
        return r.stdout.decode("latin-1")

    def root(self):
        """partition a of unit 4 as the run left it"""
        return gide211.read(gide211.load(self.platte), 4)
