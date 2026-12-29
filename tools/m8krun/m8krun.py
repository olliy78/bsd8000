"""Python side of m8krun: build the program when it is stale and hand out its path.

m8krun runs MUTOS 8000 (Z8001, UNIX V7) programs on the host; `m8krun --help` lists the options.  The sources in this
directory were copied from mutos8k-plus tools/m8krun; the Z8000 core is compiled from the emulator project.

  import m8krun
  exe = m8krun.program()      # path of an up to date m8krun; env.Missing without the emulator project

As a command: build and print the path (exit 77 without the emulator project)."""
import fcntl
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import env      # noqa: E402


class BuildError(Exception):
    pass


def sources(emu):
    """the files the binary depends on (the core of the emulator project included)"""
    core = os.path.join(emu, "core", "primitives")
    own = [os.path.join(HERE, n) for n in os.listdir(HERE) if n.endswith((".cpp", ".h")) or n == "Makefile"]
    cpu = [os.path.join(core, "z8000.h"), os.path.join(core, "z8000.cpp")]
    cpu += [os.path.join(core, "z8000", n) for n in os.listdir(os.path.join(core, "z8000"))]
    return own + cpu


def program():
    """-> path of m8krun, rebuilt first when a source is newer."""
    emu = env.emulator()
    # one build directory per emulator tree: the core is compiled in
    build = os.path.join(env.ROOT, "work", "m8krun-%08x" % (zlib.crc32(emu.encode()) & 0xFFFFFFFF))
    target = os.path.join(build, "m8krun")
    newest = max(os.path.getmtime(f) for f in sources(emu))
    os.makedirs(build, exist_ok=True)
    # the check is made under the lock: while somebody links, the program on disk is not complete
    with open(os.path.join(build, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (os.path.isfile(target) and os.path.getmtime(target) >= newest):
            r = subprocess.run(["make", "-C", HERE, "-B", "-j4", "EMU=" + emu, "BUILD=" + build, target],
                               capture_output=True, text=True)
            if r.returncode:
                raise BuildError("build of m8krun failed: " + r.stderr[-3000:])
    return target


if __name__ == "__main__":
    try:
        print(program())
    except env.Missing as e:
        print("skipped: %s" % e)
        sys.exit(env.SKIP)
