#!/usr/bin/env python3
"""Check a program with overlays: which functions can end up in an overlay?  (plan M1.3)

Code that runs at interrupt level of the kernel must not call into an overlay.  ovcheck reads the linked program
(E830, E831, also a kernel linked with ld -k; also without overlays), starts at the functions named with --root or --roots and follows calls, jumps
and fall through in the base.  It reports every way that reaches a thunk, and every call or jump through a register,
whose target it cannot know.

  ovcheck.py a.out --map                        layout, thunks and functions
  ovcheck.py unix --root intr --roots FILE      FILE: one name per line, # comments
  --allow NAME                                  accept the indirect calls and jumps in NAME (csv is allowed)

Exit status: 0 nothing leaves the base, 1 something does, 3 only calls that cannot be followed, 2 wrong use.
The symbols are needed (the program must not be stripped)."""
import argparse
import fcntl
import os
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aout     # noqa: E402
import env      # noqa: E402

SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ovcheck", "z8kflow.cpp")
PUSH, JPUNC = 0x0DF9, 0x5E08
# the thunk of a kernel (ld -k): ld r4,#function; ld r1,#segment; jp kov; overlay n is system segment n+4
LDR4IM, LDR1IM = 0x2104, 0x2101
THUNKSIZ, KTHUNKSIZ = 8, 12
ALLOWED = ("csv",)                  # jp @r1 is its return


class CheckError(Exception):
    pass


def decoder():
    """-> path of z8kflow, built when missing or older than its sources"""
    emu = env.emulator()
    build = os.path.join(env.ROOT, "work", "z8kflow-%08x" % (zlib.crc32(emu.encode()) & 0xFFFFFFFF))
    target = os.path.join(build, "z8kflow")
    deps = [SOURCE] + [os.path.join(emu, "core", "primitives", "z8000", n) for n in ("z8k_codec.h", "z8k_table.h")]
    os.makedirs(build, exist_ok=True)
    with open(os.path.join(build, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (os.path.isfile(target) and os.path.getmtime(target) >= max(os.path.getmtime(d) for d in deps)):
            r = subprocess.run(["g++", "-std=c++17", "-O1", "-I" + emu, "-o", target, SOURCE], capture_output=True,
                               text=True)
            if r.returncode:
                raise CheckError("build of z8kflow failed: " + r.stderr[-3000:])
    return target


def decode(text):
    """-> {address: (length, kind, always, target)}"""
    with tempfile.NamedTemporaryFile() as f:
        f.write(text)
        f.flush()
        r = subprocess.run([decoder(), f.name], capture_output=True, text=True, check=True)
    out = {}
    for line in r.stdout.splitlines():
        a, n, kind, always, target = line.split()
        out[int(a)] = (int(n), kind, int(always), int(target))
    return out


class Program:
    def __init__(self, data):
        o = aout.read(data)
        if not o.symbols:
            raise CheckError("no symbols")
        self.obj = o
        text = [s for s in o.symbols if s.type & aout.N_TYPE == aout.N_TEXT and s.type != aout.N_FN]
        base = [s for s in text if not s.ovly]
        handlers = {s.value: int(s.name[-1], 16) for s in base if s.name.startswith("ovhndlr")}
        words = aout.words(o.text)
        self.thunks = {}                # address -> (overlay, address of the function)
        for i in range(len(words) - 3):
            if words[i] == PUSH and words[i + 2] == JPUNC and words[i + 3] in handlers:
                self.thunks[2 * i] = (handlers[words[i + 3]], words[i + 1])
        kov = {s.value for s in base if s.name == "kov"}
        self.thunksize = THUNKSIZ
        for i in range(len(words) - 5):
            if (words[i], words[i + 2], words[i + 4]) == (LDR4IM, LDR1IM, JPUNC) and words[i + 5] in kov \
                    and words[i + 3] & 0xff == 0 and words[i + 3] >> 8 > 4:
                self.thunks[2 * i] = ((words[i + 3] >> 8) - 4, words[i + 1])
                self.thunksize = KTHUNKSIZ
        self.end = min(self.thunks) if self.thunks else len(o.text)
        # where a function of the base begins: global symbols and the names of functions of C and assembler
        self.names = {}                 # address -> name
        for s in sorted(base, key=lambda s: (not s.type & aout.N_EXT, s.name[:1] != "_", s.name)):
            if s.value < self.end and (s.type & aout.N_EXT or s.name[:1] in ("_", "~")):
                self.names.setdefault(s.value, s.name)
        self.starts = sorted(self.names)
        self.insns = decode(o.text)

    def function(self, address):
        """-> the start of the function that holds `address' of the base"""
        found = None
        for a in self.starts:
            if a > address:
                break
            found = a
        return found

    def thunk_name(self, address):
        ov, real = self.thunks[address]
        for s in self.obj.symbols:
            if s.ovly == ov and s.value == address:
                return "%s (overlay %d)" % (s.name, ov)
        for s in self.obj.symbols:
            if s.ovly == ov and s.value == real:
                return "%s (overlay %d)" % (s.name, ov)
        return "static function at %04x (overlay %d)" % (real, ov)

    def lookup(self, name):
        """-> ("base", address) or ("overlay", number) of a function; None"""
        for candidate in ("_" + name, name, "~" + name):
            for s in self.obj.symbols:
                if s.name == candidate and s.type & aout.N_TYPE == aout.N_TEXT:
                    if s.ovly:
                        return "overlay", s.ovly
                    return "base", s.value
        return None

    def follow(self, start):
        """the function at `start' -> (functions of the base it reaches, ways out, things that cannot be followed);
        the last two as lists of (address, text)"""
        i = self.starts.index(start)
        end = self.starts[i + 1] if i + 1 < len(self.starts) else self.end
        reached, leaves, unknown = set(), [], []

        def goes_to(at, target):
            if target in self.thunks:
                leaves.append((at, self.thunk_name(target)))
            elif target >= self.end:
                leaves.append((at, "%04x, outside the base" % target))
            elif not start <= target < end:
                reached.add(self.function(target))

        at = start
        last = None
        while at < end:
            length, kind, always, target = self.insns[at]
            if kind in "CJ":
                goes_to(at, target)
            elif kind == "I":
                unknown.append((at, "call through a register or table"))
            elif kind == "N":
                unknown.append((at, "jump through a register or table"))
            elif kind == "X":
                unknown.append((at, "no instruction"))
            last = (kind, always)
            at += length
        falls = last is not None and not (last[1] or last[0] == "N")
        if falls and i + 1 < len(self.starts):
            reached.add(self.starts[i + 1])
        reached.discard(None)
        return reached, leaves, unknown

    def check(self, roots, allow=ALLOWED):
        """-> (ways out of the base, things that cannot be followed), each a list of report lines"""
        leaves, unknown = [], []
        way = {}                        # function -> the way from a root
        todo = []
        for name in roots:
            found = self.lookup(name)
            if found is None:
                raise CheckError("no function %s" % name)
            if found[0] == "overlay":
                leaves.append("%s is itself in overlay %d" % (name, found[1]))
                continue
            start = self.function(found[1])
            if start not in way:
                way[start] = [self.names[start]]
                todo.append(start)
        while todo:
            f = todo.pop(0)
            reached, out, cannot = self.follow(f)
            path = " -> ".join(way[f])
            leaves += ["%s: %04x goes to %s" % (path, at, what) for at, what in out]
            if self.names[f].lstrip("_~") not in [a.lstrip("_~") for a in allow]:
                unknown += ["%s: %04x %s" % (path, at, what) for at, what in cannot]
            for g in sorted(reached):
                if g not in way:
                    way[g] = way[f] + [self.names[g]]
                    todo.append(g)
        return leaves, unknown

    def map(self):
        o = self.obj
        lines = ["magic %04x  text %d  data %d  bss %d  largest overlay %d"
                 % (o.magic, len(o.text), len(o.data), o.bss, o.max_ovl),
                 "base: functions to %04x, %d thunks, %d bytes free in its pages"
                 % (self.end, len(self.thunks), len(o.text) - self.end - self.thunksize * len(self.thunks))]
        for a in self.starts:
            lines.append("  %04x %s" % (a, self.names[a]))
        for a in sorted(self.thunks):
            lines.append("  %04x thunk %04x %s" % (a, self.thunks[a][1], self.thunk_name(a)))
        for k, v in enumerate(o.overlays or [], 1):
            if not v:
                continue
            lines.append("overlay %d: %d bytes" % (k, len(v)))
            found = {}
            for s in o.symbols:
                if s.ovly == k and s.type & aout.N_TYPE == aout.N_TEXT and s.value >= len(o.text) \
                        and s.name[:1] in ("_", "~"):
                    found.setdefault(s.value, s.name)
            lines += ["  %04x %s" % (a, found[a]) for a in sorted(found)]
        return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ovcheck.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program")
    ap.add_argument("--root", action="append", default=[], help="a function that must stay in the base")
    ap.add_argument("--roots", action="append", default=[], help="a file of such names")
    ap.add_argument("--allow", action="append", default=list(ALLOWED), help="accept indirect calls in this function")
    ap.add_argument("--map", action="store_true", help="print the layout")
    a = ap.parse_args(argv)
    try:
        roots = list(a.root)
        for name in a.roots:
            with open(name) as f:
                roots += [w for line in f for w in line.split("#")[0].split()]
        if not roots and not a.map:
            ap.error("no --root, --roots or --map")
        with open(a.program, "rb") as f:
            p = Program(f.read())
        if a.map:
            sys.stdout.write(p.map())
        leaves, unknown = p.check(roots, a.allow)
    except env.Missing as e:
        print("skipped: %s" % e)
        return env.SKIP
    except (OSError, aout.FormatError, CheckError) as e:
        print("ovcheck: %s: %s" % (a.program, e), file=sys.stderr)
        return 2
    for line in leaves:
        print("leaves the base: " + line)
    for line in unknown:
        print("cannot follow: " + line)
    return 1 if leaves else 3 if unknown else 0


if __name__ == "__main__":
    sys.exit(main())
