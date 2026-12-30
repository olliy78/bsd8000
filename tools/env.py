"""Locate the external parts the tool chain needs: the emulator project and the seed disk.

The emulator project (a5120emu) is a separate project.  Only its existing files and binaries are used; nothing there
is built or modified from here.

  emulator project   $K1520EMU, default ../a5120emu next to this repository; must contain core/primitives/z8000.cpp
                     (the Z8000 core m8krun is built from)
  k1520disktool      <emulator>/build/k1520disktool
  seed disk          $BSD8000_SEED_DISK, else <emulator>/disks/a5120_16_MUTOS/, else ../mutos8k*/[*/]disks/gebaut/

As a command: print what was found; exit status 77 when something is missing."""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED_DISK_NAME = "a5120_mutos8000_usr_mfm.hfe"
SKIP = 77


class Missing(Exception):
    """An external part is not available; the message says how to provide it."""


def emulator():
    """-> root directory of the emulator project."""
    env = os.environ.get("K1520EMU")
    path = os.path.abspath(os.path.expanduser(env or os.path.join(ROOT, os.pardir, "a5120emu")))
    if not os.path.isfile(os.path.join(path, "core", "primitives", "z8000.cpp")):
        raise Missing("emulator project a5120emu not found at %s (no core/primitives/z8000.cpp); set K1520EMU=<path to a5120emu>"
                      % path)
    return path


def disktool():
    path = os.path.join(emulator(), "build", "k1520disktool")
    if not (os.path.isfile(path) and os.access(path, os.X_OK)):
        raise Missing("k1520disktool not found at %s; build the emulator project (in its directory: tools/dev.sh build)" % path)
    return path


def seed_disk():
    env = os.environ.get("BSD8000_SEED_DISK")
    if env:
        if os.path.isfile(env):
            return os.path.abspath(env)
        raise Missing("BSD8000_SEED_DISK=%s does not exist" % env)
    emu = emulator()
    found = [os.path.join(emu, "disks", "a5120_16_MUTOS", SEED_DISK_NAME)]
    parent = os.path.dirname(ROOT)
    for pattern in ("mutos8k*/disks/gebaut", "mutos8k*/*/disks/gebaut"):
        found += sorted(glob.glob(os.path.join(parent, pattern, SEED_DISK_NAME)))
    for path in found:
        if os.path.isfile(path):
            return path
    raise Missing("seed disk %s not found in %s/disks/a5120_16_MUTOS or ../mutos8k*/disks/gebaut; "
                  "set BSD8000_SEED_DISK=<image>" % (SEED_DISK_NAME, emu))


def mutos_file(pattern, variable, what):
    """a file of the sister project mutos8k (read only): $variable, else ../mutos8k*/<pattern>"""
    env = os.environ.get(variable)
    if env:
        if os.path.isfile(env):
            return os.path.abspath(env)
        raise Missing("%s=%s does not exist" % (variable, env))
    for path in sorted(glob.glob(os.path.join(os.path.dirname(ROOT), "mutos8k*", pattern))):
        if os.path.isfile(path):
            return path
    raise Missing("%s not found as ../mutos8k*/%s; set %s=<file>" % (what, pattern, variable))


def m8kboot():
    """the CP/A program that loads MUTOS.SYS and starts the U880 program of MUTOS-plus"""
    return mutos_file(os.path.join("mutos-plus", "mutos_io", "m8kboot.com"), "BSD8000_M8KBOOT", "M8KBOOT.COM")


def boot_disks():
    """-> (CP/A disk that starts M8KBOOT, MUTOS root disk that it wants to see), both of the emulator"""
    base = os.path.join(emulator(), "disks", "a5120_16_MUTOS")
    found = [os.path.join(base, n) for n in ("a5120_mutos8000_boot_cpa_k5601.hfe", "a5120_mutos8000_root_mfm.hfe")]
    for path in found:
        if not os.path.isfile(path):
            raise Missing("disk %s of the emulator project not found" % path)
    return found


def k1520dbg():
    path = os.path.join(emulator(), "build", "k1520dbg")
    if not (os.path.isfile(path) and os.access(path, os.X_OK)):
        raise Missing("k1520dbg not found at %s; build the emulator project (in its directory: tools/dev.sh build)" % path)
    return path


def main():
    status = 0
    for name, find in (("emulator", emulator), ("disktool", disktool), ("seed disk", seed_disk)):
        try:
            print("%-10s %s" % (name, find()))
        except Missing as e:
            print("%-10s MISSING: %s" % (name, e))
            status = SKIP
    return status


if __name__ == "__main__":
    sys.exit(main())
