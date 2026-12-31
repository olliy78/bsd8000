"""Build the kernel of BSD 8000 on the host, the way `make` does it in the guest (plan M3.2, doc/kernel_build.md).

  python3 -I tools/kbuild.py [-o DIR] [-j N] [--no-cache]          the same as ./mk kernel

DIR (default work/kernel) gets a copy of the sources that are needed (DIR/src, the layout of /usr/src), in which
`conf/config BSD8000` runs; the objects and the kernel `unix` are built in DIR/src/sys/BSD8000, and DIR/unix is a
copy of it.  The object lists, the options and the rules that matter come from the Makefiles that config wrote
(Makefile, Make.z8001, Make.sys): nothing is repeated here.  The compiler, assembler and linker are those of stage 2
(tools/tc.py), run under m8krun.

Exit status 0; 1 for an error of config, a pass or checksys; 77 when the emulator project or the seed disk is
missing."""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "m8krun"))
import env      # noqa: E402
import tc       # noqa: E402

SRC = os.path.join(tc.env.ROOT, "usr", "src")
MACHINE = "BSD8000"
# what a kernel build needs below /usr/src: the system sources and, for the routines of the C library that the
# kernel links (Make.z8001), those
TREES = ("sys", "lib/libc/z8001/crt", "lib/libc/gen", "lib/libc/compat-sys5")


class BuildError(Exception):
    pass


def stage_sources(directory, edits=None):
    """copy the trees into directory/src -> its path.  `edits` maps a path relative to usr/src to
    [(old, new)] changes of the copy (counter-checks of the tests)."""
    src = os.path.join(directory, "src")
    shutil.rmtree(src, ignore_errors=True)
    for name in TREES:
        shutil.copytree(os.path.join(SRC, name), os.path.join(src, name), symlinks=True)
    for name, changes in (edits or {}).items():
        path = os.path.join(src, name)
        files = {name: tc._read(path)}
        tc._edit(files, {name: changes})
        with open(path, "wb") as f:
            f.write(files[name])
    return src


def configure(src, machine=MACHINE):
    """run conf/config in the copy -> the directory of the machine"""
    conf = os.path.join(src, "sys", "conf")
    out = os.path.join(src, "sys", machine)
    shutil.rmtree(out, ignore_errors=True)
    r = subprocess.run(["sh", "config", machine], cwd=conf, capture_output=True, text=True)
    if r.returncode or not os.path.isfile(os.path.join(out, "Makefile")):
        raise BuildError("config %s failed (status %d):\n%s%s" % (machine, r.returncode, r.stdout, r.stderr))
    return out


class Makefile:
    """the macros of a makefile: `NAME= value`, continued lines, ${NAME}"""

    def __init__(self, path, overrides=None):
        with open(path, encoding="ascii") as f:
            text = f.read()
        text = re.sub(r"\\\n\s*", " ", text)
        self.macros, self.rules = {}, {}
        target = None
        for line in text.split("\n"):
            if line.startswith("\t"):
                if target:
                    self.rules[target].append(line.strip())
                continue
            line = line.split("#", 1)[0].rstrip()
            m = re.match(r"^([A-Za-z_]\w*)\s*=\s*(.*)$", line)
            if m:
                self.macros[m.group(1)] = m.group(2)
                target = None
                continue
            m = re.match(r"^([^\s:=]+)\s*:", line)
            if m:
                target = m.group(1)
                self.rules[target] = []
        self.macros.update(overrides or {})

    def expand(self, text, depth=0):
        if depth > 20:
            raise BuildError("macro defined by itself in " + text)
        return re.sub(r"\$\{(\w+)\}|\$\((\w+)\)",
                      lambda m: self.expand(self.macros.get(m.group(1) or m.group(2), ""), depth + 1), text)

    def words(self, name):
        return self.expand(self.macros.get(name, "")).split()


class Kernel:
    """what the Makefiles of a configured directory say"""

    def __init__(self, build):
        self.build = build
        self.top = Makefile(os.path.join(build, "Makefile"))
        flags = self.top.words("CFLAGS")
        self.opt = "-O" in flags
        self.defines = [w[2:] for w in flags if w.startswith("-D")]
        self.includes = [w[2:] for w in flags if w.startswith("-I")]
        unknown = [w for w in flags if w != "-O" and w[:2] not in ("-D", "-I")]
        if unknown:
            raise BuildError("CFLAGS has %s" % unknown)
        # the objects in the order of the command line of ld
        self.link = self.top.words("LD_KOBJ")
        self.base = self.top.words("BASE")
        # MOVk: machine dependent modules of an overlay, compiled by Make.z8001
        self.overlays = [self.top.words("OV%d" % k) + self.top.words("MOV%d" % k) for k in (1, 2, 3)]
        self.ldflags = None
        for line in self.top.rules.get("unix", []):
            words = self.top.expand(line).split()
            if words[:1] == ["ld"]:
                self.ldflags = words[1:words.index("-o")]
        if self.ldflags is None:
            raise BuildError("no ld command in the rule of unix")
        # {object: directory list} by the makefile that makes it
        self.sources = {}
        sysmk = Makefile(os.path.join(build, "Make.sys"))
        for o in self.base + [o for k in (1, 2, 3) for o in self.top.words("OV%d" % k)]:
            self.sources[o] = self.find(o, sysmk.words("VPATH")[0].split(":"), (".c",))
        machine = Makefile(os.path.join(build, "Make.z8001"))
        path = machine.words("VPATH")[0].split(":")
        for o in machine.words("COBJS"):
            self.sources[o] = self.find(o, path, (".c",))
        for o in machine.words("SOBJS"):
            self.sources[o] = self.find(o, path, (".s",))
        for o in ("vers.o", "param.o", "ioconf.o"):
            self.sources[o] = self.find(o, ["."], (".c",))
        missing = [o for o in self.link if o.endswith(".o") and o not in self.sources]
        if missing:
            raise BuildError("no rule makes %s" % " ".join(missing))
        self.genassym = os.path.join(machine.words("M")[0], "genassym.c")
        self.checksys = None
        for line in self.top.rules.get("checksys", []):
            self.checksys = [w for w in self.top.expand(line).split() if w.endswith(".c")][0]

    def find(self, obj, path, suffixes):
        """-> the source of `obj`, relative to the build directory"""
        stem = os.path.splitext(obj)[0]
        for directory in ["."] + path:
            for suffix in suffixes:
                name = os.path.join(directory, stem + suffix)
                if os.path.isfile(os.path.join(self.build, name)):
                    return os.path.normpath(name)
        raise BuildError("no source for %s in %s" % (obj, ":".join(path)))


class Builder:
    def __init__(self, src, build, tools, jobs=None, cache=tc.DEFAULT_CACHE):
        self.src, self.build, self.tools, self.cache = src, build, tools, cache
        self.jobs = jobs or tc.default_jobs()
        self.kernel = Kernel(build)
        self.relative = os.path.relpath(build, src)

    def preprocess(self, source, out, options=()):
        k = self.kernel
        return tc.preprocess_tree(source, out, self.tools, self.build, self.src, k.includes, k.defines, options)[0]

    def compile(self, source, obj, opt=None):
        """`source` (relative to the build directory) -> build/obj, as the rule .c.o or .s.o does it"""
        stem = os.path.splitext(os.path.basename(obj))[0]
        tmp = os.path.join(self.build, "tmp.d", stem)
        os.makedirs(tmp, exist_ok=True)
        if source.endswith(".s"):
            text = self.preprocess(source, os.path.join(tmp, stem + ".s"), ["-P"])
        else:
            text = self.preprocess(source, os.path.join(tmp, stem + ".i"))
        r = tc.compile(text, tmp, self.tools, opt=self.kernel.opt if opt is None else opt, cache=self.cache)
        shutil.copy(r.path, os.path.join(self.build, obj))
        return r.messages

    def program(self, source, name, opt):
        """a program that runs in the guest, linked with the C library"""
        self.compile(source, name + ".o", opt)
        out = os.path.join(self.build, name)
        tc.link([os.path.join(self.build, name + ".o")], out, self.tools, separate=False, cache=self.cache)
        return out

    def assym(self):
        program = self.program(self.kernel.genassym, "genassym", True)
        status, text = tc.run_guest(program, [], self.build, abi="bsd")
        if status:
            raise BuildError("genassym: status %s\n%s" % (status, text))
        with open(os.path.join(self.build, "assym.h"), "wb") as f:
            f.write(text.encode("latin-1"))

    def objects(self, names=None):
        names = names or sorted(self.kernel.sources)
        messages = []
        with concurrent.futures.ThreadPoolExecutor(self.jobs) as pool:
            def one(obj):
                return obj, self.compile(self.kernel.sources[obj], obj)
            for obj, text in pool.map(one, names):
                if text.strip():
                    messages.append("%s: %s" % (obj, text.strip()))
        return messages

    def link(self, out="unix", ldflags=None):
        """ld of the objects, under their own names, as in the directory of the machine -> its messages"""
        items = self.kernel.link
        files = {n: tc._read(os.path.join(self.build, n)) for n in items if n.endswith(".o")}
        args = (self.kernel.ldflags if ldflags is None else ldflags) + ["-o", out] + items
        result, messages = tc._step("ld", self.tools.newld or self.tools.ld, args, files, [out], self.cache,
                                    source=out, abi=self.tools.abi)
        if "ndefined" in messages or "multiply" in messages:
            raise tc.ToolError("ld", 0, messages, out)
        tc._write_atomic(os.path.join(self.build, out), result[out], 0o755)
        return messages

    def boot(self):
        """the boot program of sys/z8001stand, as its Makefile makes it -> path of the program"""
        directory = os.path.join(self.src, "sys", "z8001stand")
        tmp = os.path.join(self.build, "tmp.d", "boot")
        os.makedirs(tmp, exist_ok=True)
        makefile = Makefile(os.path.join(directory, "Makefile"))
        items = makefile.expand(makefile.rules["boot"][0]).split()[4:]        # ld -X -o boot OBJECTS
        files = {}
        for obj in items:
            stem = obj[:-2]
            d = os.path.join(tmp, stem)
            os.makedirs(d, exist_ok=True)
            crt = os.path.join(self.src, "lib", "libc", "z8001", "crt", stem + ".s")
            source = crt if os.path.isfile(crt) else os.path.join(directory, stem + ".s")
            if os.path.isfile(source):
                text = tc.preprocess_tree(os.path.relpath(source, self.build), os.path.join(d, stem + ".s"),
                                          self.tools, self.build, self.src, [".."], [], ["-P"])[0]
                r = tc.compile(text, d, self.tools, opt=False, cache=self.cache)
            else:
                text = tc.preprocess_tree(os.path.relpath(os.path.join(directory, stem + ".c"), self.build),
                                          os.path.join(d, stem + ".i"), self.tools, self.build, self.src,
                                          [".."], ["STANDALONE"])[0]
                r = tc.compile(text, d, self.tools, opt=True, cache=self.cache)
            files[obj] = tc._read(r.path)
        out = os.path.join(self.build, "boot")
        result, _ = tc._step("ld", self.tools.newld or self.tools.ld, ["-X", "-o", "boot"] + items, files,
                             ["boot"], self.cache, source=out, abi=self.tools.abi)
        tc._write_atomic(out, result["boot"], 0o755)
        return out

    def check(self, program="unix"):
        """checksys of the kernel -> (status, output)"""
        checksys = self.program(self.kernel.checksys, "checksys", self.kernel.opt)
        return tc.run_guest(checksys, [program], self.build, abi="bsd")


def toolset(jobs=None, cache=tc.DEFAULT_CACHE, outdir=None):
    """stage 2: the tools of BSD 8000 compiled by themselves' predecessor"""
    return tc.build_toolchain(outdir or os.path.join(tc.WORK, "stages"), jobs, cache, stages=2).tools


def build(directory, tools=None, jobs=None, cache=tc.DEFAULT_CACHE, edits=None):
    """-> (Builder, output of checksys, messages of the passes); the kernel is directory/unix"""
    directory = os.path.abspath(directory)
    tools = tools or toolset(jobs, cache)
    src = stage_sources(directory, edits)
    out = os.path.join(directory, "unix")
    if os.path.exists(out):
        os.unlink(out)
    b = Builder(src, configure(src), tools, jobs, cache)
    b.assym()
    messages = b.objects()
    messages.append(b.link())
    status, report = b.check()
    if status:
        raise BuildError("checksys: status %s\n%s" % (status, report))
    shutil.copy(os.path.join(b.build, "unix"), out)
    shutil.copy(b.boot(), os.path.join(directory, "boot"))
    shutil.rmtree(os.path.join(b.build, "tmp.d"), ignore_errors=True)
    return b, report, [m for m in messages if m.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kbuild.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", dest="outdir", default=os.path.join(tc.WORK, "kernel"), help="default: work/kernel")
    ap.add_argument("-j", type=int, dest="jobs")
    ap.add_argument("--no-cache", action="store_true", help="compile everything, read and write no cache")
    a = ap.parse_args(argv)
    try:
        b, report, messages = build(a.outdir, jobs=a.jobs, cache=None if a.no_cache else tc.DEFAULT_CACHE)
    except env.Missing as e:
        print("skipped: %s" % e)
        return env.SKIP
    except (BuildError, tc.ToolError, OSError) as e:
        print("kbuild: %s" % e, file=sys.stderr)
        return 1
    for m in messages:
        print(m)
    sys.stdout.write(report)
    path = os.path.join(a.outdir, "unix")
    print("%s: text %d, data %d, bss %d bytes" % ((path,) + tc.sizes(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
