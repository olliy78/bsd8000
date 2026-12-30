"""Build and run programs with the libc of 2.11BSD (plan M1.6, tc.Toolset.bsd()) under m8krun --abi bsd, and compare
portable C programs with the same program built by the host compiler."""
import os
import subprocess

import bsdutil
import tc

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "libc")
SRC = os.path.join(tc.env.ROOT, "usr", "src")


def text(name):
    with open(os.path.join(DATA, name), encoding="ascii") as f:
        return f.read()


class Libc:
    """tc.Toolset.bsd() and the directory programs are built into"""

    def __init__(self, directory, **kw):
        self.dir = str(directory)
        self.tools = tc.Toolset.bsd(outdir=os.path.join(self.dir, "libc"), **kw)

    def objects(self, files, opt=True, where="obj", defines=("z8001",), includes=()):
        """compile {name: text} or [host paths] -> {name: object path}"""
        d = os.path.join(self.dir, where)
        os.makedirs(d, exist_ok=True)
        out = {}
        for name in files:
            path = name
            if isinstance(files, dict):
                path = os.path.join(d, name)
                with open(path, "w", encoding="ascii") as f:
                    f.write(files[name])
            out[os.path.basename(path)] = tc.compile(path, d, self.tools, opt=opt and path.endswith(".c"),
                                                     defines=list(defines) if path.endswith(".c") else [],
                                                     includes=list(includes)).path
        return out

    def program(self, name, files, opt=True, separate=True, overlays=(), **kw):
        """`files` {name: text} or host paths -> path of the program; `overlays`: lists of names for -Z"""
        objs = self.objects(files, opt=opt, where="obj-" + name, **kw)
        grouped = {n for g in overlays for n in g}
        items = [p for n, p in objs.items() if n not in grouped]
        for group in overlays:
            items += ["-Z"] + [objs[n] for n in group]
        if overlays:
            items += ["-Y"]
        return tc.link(items, os.path.join(self.dir, name), self.tools, separate=separate).path


def run(program, cwd, args=(), mounts=None, timeout=60, stdin=None, options=()):
    """-> (status, output as str) under m8krun --abi bsd with `cwd` as /w"""
    kw = {}
    if stdin is not None:
        kw["input"] = stdin.encode("latin-1")
    r = bsdutil.run(str(program), cwd, args, options=options, mounts=mounts, timeout=timeout, **kw)
    return r.returncode, r.stdout.decode("latin-1")


def output(program, cwd, args=(), **kw):
    status, out = run(program, cwd, args, **kw)
    assert status == 0, "status %s\n%s" % (status, out[-3000:])
    return out


def host(source, directory, args=(), name="host", stdin=None, flags=(), env=None):
    """compile the portable C `source` with the host compiler and run it -> its output"""
    os.makedirs(str(directory), exist_ok=True)
    c = os.path.join(str(directory), name + ".c")
    with open(c, "w", encoding="ascii") as f:
        f.write(source)
    exe = os.path.join(str(directory), name)
    subprocess.run(["cc", "-std=gnu89", "-w", "-fsigned-char", "-o", exe, c, "-lm"] + list(flags),
                   check=True, capture_output=True)
    r = subprocess.run([exe] + list(args), cwd=str(directory), capture_output=True, timeout=60,
                       input=None if stdin is None else stdin.encode("latin-1"), env=env or {"LC_ALL": "C", "TZ": "UTC"})
    return r.stdout.decode("latin-1")


def first_difference(got, want):
    """the lines that differ, for an assertion message"""
    g, w = got.splitlines(), want.splitlines()
    out = ["line %d: got %r, want %r" % (k + 1, a, b) for k, (a, b) in enumerate(zip(g, w)) if a != b]
    if len(g) != len(w):
        out.append("%d lines, want %d" % (len(g), len(w)))
    return "\n".join(out[:8])


def same(got, want):
    assert got == want, first_difference(got, want)
