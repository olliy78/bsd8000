"""Run the kernel on the emulated A5120.16 (plan M3.3): the CP/A disk of the emulator starts M8KBOOT, which loads
our boot program (in place of MUTOS.SYS) and the U880 program of MUTOS-plus.  Before the operator releases the U8001
the debugger puts the kernel into memory as machine/bootcon.h says: header, text, data.

Every run has its own directory, works on copies of the disks and is ended by a time limit."""
import os
import re
import shutil
import struct
import subprocess
import sys

import aout
import env

PAGE = 4096
HEADER = 0xEC00         # BC_HEADER
MARK = 0xEC30           # BC_MARK: the kernel is in memory, the boot program reads no disk
TEXT = 0x10000          # BC_TEXTPAGE
RELEASE = "keys r"      # M8KBOOT waits here: the U8001 is still in reset


def parts(boot, unix):
    """-> (image of the boot program, [(physical address, bytes)] of the kernel)"""
    b = aout.read(open(boot, "rb").read())
    raw = open(unix, "rb").read()
    u = aout.read(raw)
    text = u.text + b"".join(u.overlays)
    assert len(u.text) % PAGE == 0 and all(len(v) % PAGE == 0 for v in u.overlays)
    return b.text + b.data, [(HEADER, raw[:48]), (MARK, b"\x5a\xa5"), (TEXT, text), (TEXT + len(text), u.data)]


class Run:
    def __init__(self, directory, boot, unix):
        self.directory = os.path.abspath(str(directory))
        os.makedirs(self.directory, exist_ok=True)
        self.image, self.loads = parts(boot, unix)

    def path(self, name):
        return os.path.join(self.directory, name)

    def write(self, name, data):
        with open(self.path(name), "wb") as f:
            f.write(data)
        return self.path(name)

    def disks(self):
        cpa, root = env.boot_disks()
        boot = self.path("boot.hfe")
        shutil.copyfile(cpa, boot)
        shutil.copyfile(root, self.path("root.hfe"))
        self.write("MUTOS.SYS", self.image)
        shutil.copyfile(env.m8kboot(), self.path("M8KBOOT.COM"))
        tool = env.disktool()
        subprocess.run([tool, "rm", boot, "MUTOSIO.IMG", "MUTOS.SYS", "M8KBOOT.COM"], check=True, capture_output=True)
        subprocess.run([tool, "put", boot, self.path("M8KBOOT.COM"), self.path("MUTOS.SYS")], check=True,
                       capture_output=True)

    def start(self, load=True):
        """the debugger commands from the CP/A prompt until the U8001 is released"""
        script = ['gscreen "A>" 300000000', "keys M8KBOOT\\r", 'gscreen "ready (r)" 300000000']
        if load:
            for n, (address, data) in enumerate(self.loads):
                self.write("load%d" % n, data)
                script.append("load %s em:%X" % (self.path("load%d" % n), address))
        return script + [RELEASE]

    def run(self, after, em="em1024+mapper", options=(), load=True, timeout=300):
        """`after`: debugger commands once the U8001 runs -> the log"""
        self.disks()
        script = self.start(load) + list(after) + ["q"]
        self.write("script", ("\n".join(script) + "\n").encode())
        command = [env.k1520dbg(), "--em", em, "--laderom", "ul4", "--laufwerke", "K5601,K5601,K5601,K5601",
                   self.path("boot.hfe"), "-b", self.path("root.hfe"), "-c", self.path("root.hfe"),
                   "-d", self.path("root.hfe"), "-x", self.path("script")] + list(options)
        r = subprocess.run(command, cwd=self.directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, env=dict(os.environ, TMPDIR=self.directory))
        log = r.stdout.decode("latin-1")
        self.write("log", r.stdout)
        return log


def screens(log):
    """-> the screens the log shows, each as a list of lines without the frame"""
    out, cur = [], []
    for line in log.split("\n"):
        m = re.match(r"^  \|(.{80})\|\s*$", line)
        if m:
            cur.append(m.group(1).rstrip())
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def screen(log):
    """the last screen as one text"""
    return "\n".join(screens(log)[-1])
