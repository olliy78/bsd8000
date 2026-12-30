"""Tool chain driver: the MUTOS 8000 compiler passes (the "seed tools") and our own passes, run on the host under m8krun.

  python3 -I tools/tc.py seed                              unpack the seed tools, print their directory
  python3 -I tools/tc.py cpp|c0|c1|c2                      build cpp, c0, c1 or c2 of 2.11BSD with the seed tools
                                                           (stage 1), print its path
  python3 -I tools/tc.py as|ld|nm|ar|ranlib|size|strip     build the assembler or object file tool (stage 1), print its path
  python3 -I tools/tc.py libc                              build the libc of 2.11BSD, print the path of libc.a
  python3 -I tools/tc.py toolchain [-o DIR] [-j N] [--no-cache]
                                                           stage 1, 2, 3, compare 2 and 3, install (doc/toolchain.md)
  python3 -I tools/tc.py cc [-O] [-S|-c|-E] [-i] [-D X] [-I DIR] [-o OUT] [--c0 FILE] [--stage1] FILE...

Exit status 0; 1 for an error of a pass; 77 when the emulator project or the seed disk is missing.

The passes and their command lines
  cpp  cpp [-DNAME] [-IDIR] IN OUT        seed: V7 cpp, 8 significant characters in macro names, no #elif, below 500
                                           macros.  Stage 1: cpp of 2.11BSD; its options stand before the files.
  c0   c0 [-u] SOURCE TEMP1 TEMP2 [-P] [-w]
       (2.11BSD c00.c main)  TEMP1 gets the intermediate code; TEMP2 the string literals, which c1 reads after TEMP1.
       -u: plain char is unsigned; -P: profiling; -w: no warnings; -V: accepted and ignored.  Messages go to stderr as
       "file:line: text"; the exit status is 1 after an error.  c0 creates /tmp/proto.* for prototypes.
  c1   c1 TEMP1 TEMP2 OUT.s
       Our c1 (stage 1) calls run-time routines of usr/src/lib/libc/z8001/crt, which link() adds (libz.a).  Names
       have up to 32 characters ("_" included); the seed as keeps 8, name_collisions() reports those that become equal.
  c2   c2 [-n] IN.s OUT.s                  optimizer (-O); -n: statistics on stderr
  as   as -u -o OUT.o IN.s             stage1(): the as of BSD 8000 (build_as); stage1(newas=False): the seed one
  ld   ld -X [-i] [-s] -o OUT crt0.o OBJ... libc.a      -i: separate I and D (magic E811)
       With Toolset.newld (the default of stage1(), build_ld) link() converts crt0, libc and objects of the seed as
       with objconv (long names: lib/libc/z8001/seed/longnames) and runs the ld of 2.11BSD instead of the seed one.

As a module
  Seed().directory()                    the unpacked seed tools
  Toolset.seed() / Toolset.stage1()     the set of passes in use; .replace(c0=path) swaps one pass
  Toolset.bsd()                         stage 1 linking with the libc of 2.11BSD (build_libc), for m8krun --abi bsd
  Toolset.stage2()                      the self-built tools, which run under m8krun --abi bsd; build_toolchain()
  compile(source, outdir, tools, ...)   -> Result;  compile_many() in parallel;  link();  build_c0()
  ToolError(passname, status, output)   every failure of a pass

The c0 of 2.11BSD writes an intermediate format that the seed c1 does not read: Toolset.stage1() holds c0, c1 and c2 of
2.11BSD, so `cc --stage1` makes runnable programs.  It also holds the cpp of 2.11BSD (build_cpp), which the seed cpp
cannot preprocess: the preprocessor of the host makes a first one, which then preprocesses the sources of the second.
build_cc() makes cc.c of 2.11BSD, the driver that runs in the guest (not used by this module).

Every pass runs in a private directory seen by the program as /w, with a private /tmp.  The source is copied there
under its own name, with the .c and .h files beside it and the headers in its sys/, so messages name file and line of
the original.  Include directories given with -I are copied too.  #include "../x.h" is not supported.  Results are cached in work/cache by a hash of everything a pass sees: the pass and m8krun binaries, the command
line, the input files and (for cpp) the system headers.  BSD8000_CACHE names another cache directory, for example one
shared by several worktrees."""
import argparse
import concurrent.futures
import dataclasses
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "m8krun"))
import cvopt    # noqa: E402
import env      # noqa: E402
import ircode   # noqa: E402
import m8krun   # noqa: E402
import aout     # noqa: E402
import objconv  # noqa: E402

WORK = os.path.join(env.ROOT, "work")
CCOM = os.path.join(env.ROOT, "usr", "src", "lib", "ccom")
MEMSET = os.path.join(env.ROOT, "usr", "src", "lib", "libc", "compat-sys5", "memset.c")
C0_MODULES = ("c00.c", "c01.c", "c02.c", "c03.c", "c04.c", "c05.c", "ansi.c")
C1DIR = os.path.join(CCOM, "z8001")    # the machine dependent files of c1
C2DIR = os.path.join(env.ROOT, "usr", "src", "lib", "c2")
C2_MODULES = ("c20.c", "z8001/c21.c", "z8001/c22.c")       # of C2DIR, compiled with -Dz8001
Z8001LIB = os.path.join(env.ROOT, "usr", "src", "lib", "libc", "z8001")
HELPERS = os.path.join(Z8001LIB, "crt")          # the arithmetic of c1 and csv, cret
# the rest of libz.a (stage 1 on the seed libc): overlay run time and fltused, which the real libc has in pfcom.o; the
# order matters for the seed ld: ovtop behind the module that uses it
HELPERS_MORE = (os.path.join(Z8001LIB, "gen", "ovhndlr.s"), os.path.join(Z8001LIB, "gen", "ovtop.s"),
                os.path.join(Z8001LIB, "seed", "fltused.s"))
AR_MAGIC = b"\xff\x65"         # 0177545
CPPDIR = os.path.join(env.ROOT, "usr", "src", "lib", "cpp")
INCLUDE = os.path.join(env.ROOT, "usr", "include")       # headers of this tree
LIBC = os.path.join(env.ROOT, "usr", "src", "lib", "libc")
# cpp of 2.11BSD (lib/cpp/Makefile: LIBVMF, 12 pages) on the MUTOS seed libc: headers for that libc first, then those
# of the seed (stdio, stat: the layouts of V7), then those of this tree
SRC = os.path.join(env.ROOT, "usr", "src")
# temporary helpers for programs on the MUTOS seed libc, until the libc of 2.11BSD (plan M1.6)
SEEDLIB = os.path.join(LIBC, "z8001", "seed")
CPP_HEADERS = os.path.join(SEEDLIB, "include")
LONGNAMES = os.path.join(SEEDLIB, "longnames")     # names of the seed libc longer than 8 characters (objconv)
CPP_DEFINES = ("z8001", "LIBVMF=1", "NVMPGS=12")
# relative to usr/src: cpp, its virtual memory library, and what it needs from the libc of 2.11BSD
CPP_MODULES = ("lib/cpp/cpp.c", "lib/cpp/cpc.c", "lib/cpp/token.c", "usr.lib/libvmf/vmf.c", "lib/libc/gen/bzero.c",
               "lib/libc/compat-sys5/memcpy.c", "lib/libc/compat-sys5/memset.c", "lib/libc/compat-sys5/strchr.c",
               "lib/libc/compat-sys5/strrchr.c", "lib/libc/stdlib/getopt.c", "lib/libc/z8001/seed/compat.c",
               "lib/cpp/z8001/compat.c")
C1_MODULES = ("c10.c", "c11.c", "c12.c", "c13.c")          # of CCOM, compiled with -Dz8001
C1_Z8001 = ("c10.c", "c11.c", "c13.c", "c14.c")            # of C1DIR
# c1 converts floating constants with atof: the one of the libc of BSD 8000, exact for IEEE doubles (the seed one traps on
# DBL_MAX and is inexact)
C1_ATOF = os.path.join(env.ROOT, "usr", "src", "lib", "libc", "z8001", "gen", "atof.c")
C1_NO_OPT = ()              # modules ("c12.c", "z8001/c10.c") that are not optimised
TOOLS_NO_OPT = ("bin/as/z8001/as_y.c", "bin/as/z8001/as_tab.c")     # modules of TOOLS that c2 cannot hold
TIMEOUT = 900               # seconds for one pass

SEED_SHA256 = {
    "lib/cpp": "6d16e08c409258555e018f66e7a4ff641391f1cb75d6e9fd1bdd7c3885731df0",
    "lib/c0": "1c7acb9c5150a1b4251133ee7c7e7a8275f86dcec874ea57ac0bff2d21eef579",
    "lib/c1": "fab6f68a4a1062c0669ecbf291b95f2ef79a72269e8eb891531465096064af38",
    "lib/c2": "06ca3e6ce7e1e0fa50253c39028a5689b051a941f274a7ccc26ca1c08a0c3e43",
    "bin/as": "bf1156e7ef0bef1c38a5fdbbf56d6cb37f9bb18bed647af168c2b8747e83bb0a",
    "bin/ld": "3d9daeae90f268a93cffe2ebbcc0271d4faf6e6e61f8cf368f860bbd385d4539",
    "lib/crt0.o": "ba3a619d35fdfb18d7a80de62a6ea50611ea3a6f24949480b99f919c77ef049e",
    "lib/libc.a": "59a489a5c84e5b8d13461d7e7d4016fded040453ddd05330633d93c5bcbd9cfd",
}

# Changes made to the COPY of a source that a seed tool or the seed headers see (the files in the tree stay as they
# are).  Each text must occur exactly once, so a changed original is noticed.  See doc: needed to build stage 1.
# Those for c00.c and c11.c are for the seed c0 alone and are left out when the c0 of 2.11BSD compiles; the others
# replace headers that the seed libc does not have.
SEED_C0_ONLY = ("c00.c", "c11.c")
BOOTSTRAP_EDITS = {
    "c00.c": [
        # The seed c0 has no "unsigned long".  For a 32 bit x, (unsigned long)x > 32767 exactly when x > 32767 or x < 0.
        ("if ((unsigned long)lcval > MAXINT)", "if (lcval > MAXINT || lcval < 0)"),
    ],
}


# The same for c1.  The seed has no <setjmp.h>, and the one of 2.11BSD declares prototypes; the jmp_buf of the seed
# setjmp() needs 3 words.
C1_BOOTSTRAP_EDITS = {
    "c1.h": [("#include <setjmp.h>", "typedef int jmp_buf[10];")],
    "c12.c": [("#include <sys/param.h>\t\t/* for MAX */", "#define\tMAX(a,b)\t((a)>(b)?(a):(b))")],
    # the seed compiler wants the storage class first
    "c11.c": [("unsigned register at, st;", "register unsigned at, st;")],
}


# Only for the c0 without -Dz8001, which the tests compare with the one for the Z8001:
# getcc() reads the value of a one character constant from the low byte of cval through a char, which is right only for
# the byte order and the signed char of the PDP-11.  (A cval = *(char *)&cval makes the seed c2 run for ever.)
PDP11_EDITS = {"c00.c": [("\t\trealc = cval;\n\t\tcval = realc;",
                          "\t\tcval = (cval >> 8) & 0377;\n\t\tif (cval & 0200) cval |= 0177400;")]}


class ToolError(Exception):
    """A pass failed: passname, exit status (None: no run or timeout), output of the pass."""

    def __init__(self, passname, status, output, source=None):
        self.passname, self.status, self.output, self.source = passname, status, output, source
        super().__init__("%s%s failed (status %s): %s" % (passname, " on %s" % source if source else "", status,
                                                          output.strip()))


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _write_atomic(path, data, mode=0o644):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _tree(directory, keep):
    """-> {relative name: bytes} of the files below `directory` for which keep(relative name) is true."""
    out = {}
    for top, dirs, names in os.walk(directory):
        dirs.sort()
        for n in sorted(names):
            path = os.path.join(top, n)
            rel = os.path.relpath(path, directory)
            if os.path.isfile(path) and keep(rel):
                out[rel] = _read(path)
    return out


class Seed:
    """The seed tools, unpacked once from the usr disk into work/seed."""

    def __init__(self, directory=None):
        self.path = directory or os.path.join(WORK, "seed")

    def _good(self):
        return all(os.path.isfile(os.path.join(self.path, n)) and _sha_file(os.path.join(self.path, n)) == s
                   for n, s in SEED_SHA256.items())

    def directory(self):
        if self._good():
            return self.path
        disk, tool = env.seed_disk(), env.disktool()
        parent = os.path.dirname(self.path)
        os.makedirs(parent, exist_ok=True)
        tmp = tempfile.mkdtemp(dir=parent, prefix="seed.tmp.")
        try:
            r = subprocess.run([tool, "get", disk, "bin/*", "include/*", "lib/*", "--to", tmp], capture_output=True)
            if r.returncode:
                raise ToolError("k1520disktool", r.returncode, r.stderr.decode("latin-1"), disk)
            for top, _, names in os.walk(tmp):
                for n in names:
                    if n.endswith(".fileinfo"):
                        os.unlink(os.path.join(top, n))
            for name, want in SEED_SHA256.items():
                path = os.path.join(tmp, name)
                got = _sha_file(path) if os.path.isfile(path) else "missing"
                if got != want:
                    raise ToolError("seed", None, "%s from %s has sha256 %s, expected %s" % (name, disk, got, want))
                os.chmod(path, 0o755)
            os.chmod(tmp, 0o755)
            for _ in range(3):
                try:
                    os.rename(tmp, self.path)
                    return self.path
                except OSError:                 # somebody else was faster, or a damaged directory is in the way
                    if self._good():
                        return self.path
                    old = tempfile.mkdtemp(dir=parent, prefix="seed.old.")
                    try:
                        os.rename(self.path, old)
                    except OSError:
                        pass
                    shutil.rmtree(old, ignore_errors=True)
            raise ToolError("seed", None, "cannot install the seed tools in " + self.path)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@dataclasses.dataclass(frozen=True)
class Toolset:
    """Host paths of the passes and libraries; `include` is the directory the guest sees as /usr/include."""
    cpp: str
    c0: str
    c1: str
    c2: str
    as_: str
    ld: str
    crt0: str
    libc: str
    include: str
    helpers: str = None     # archive of the run-time routines our c1 calls, linked before libc
    newld: str = None       # the ld of 2.11BSD (build_ld): link() then converts its inputs and uses it instead of `ld`
    newas: bool = False     # `as_` is the as of BSD 8000 (build_as), whose objects only `newld` reads
    abi: str = "mutos"      # the system call interface the passes themselves run under: m8krun --abi

    @classmethod
    def seed(cls, seed=None):
        d = (seed or Seed()).directory()
        j = lambda n: os.path.join(d, n)
        return cls(cpp=j("lib/cpp"), c0=j("lib/c0"), c1=j("lib/c1"), c2=j("lib/c2"), as_=j("bin/as"), ld=j("bin/ld"),
                   crt0=j("lib/crt0.o"), libc=j("lib/libc.a"), include=j("include"))

    @classmethod
    def stage1(cls, include=None, newld=True, newas=None, outdir=None, **kw):
        """cpp, c0, c1 and c2 of 2.11BSD with the as and ld of BSD 8000, all built by the seed tools.  newld=False:
        the seed ld and with it the seed as; newas=False: only the seed as.  `include` is the /usr/include of the
        compiled programs, include_tree() for the headers of this tree; default: those of the seed, which belong to the
        libc that link() uses.  outdir: build below it instead of work/stage1.  kw: jobs, cache."""
        newas = newld if newas is None else newas
        if newas and not newld:
            raise ToolError("driver", None, "the new as needs the new ld")
        t = cls.seed()
        work = outdir or os.path.join(WORK, "stage1")
        cache = {"cache": kw["cache"]} if "cache" in kw else {}
        t = t.replace(c0=build_c0(t, outdir, **kw), c1=build_c1(t, outdir, **kw), c2=build_c2(t, outdir, **kw),
                      helpers=build_helpers(t, outdir, **cache))
        t = t.replace(cpp=build_cpp(t, outdir, **kw))
        if newld:
            boot = os.path.join(work, "boot")       # apart from what `tc.py ld` and `tc.py as` write
            ld = build_ld(t, boot, **kw)
            if newas:
                assembler = build_as(t.replace(newld=ld), boot, **kw)
                t = t.replace(as_=assembler, newas=True)
                t = t.replace(helpers=build_helpers(t, os.path.join(work, "helpers"), **cache))
            t = t.replace(newld=ld)
        return t.replace(include=include or t.include)

    @classmethod
    def bsd(cls, tools=None, outdir=None, **kw):
        """stage 1 with the headers of this tree, linking with crt0 and libc.a of 2.11BSD (build_libc): the programs
        run under m8krun --abi bsd"""
        t = tools or cls.stage1(include=include_tree())
        lib = build_libc(t, outdir, **kw)
        return t.replace(crt0=lib.crt0, libc=lib.libc, helpers=None)

    @classmethod
    def stage2(cls, outdir=None, jobs=None, cache=None):
        """the self-built tool chain (plan M1.4): the tools of BSD 8000 compiled by stage 1, linked with the libc of 2.11BSD,
        running under m8krun --abi bsd.  Built below `outdir` (default work/stages); cache: a Cache (default: DEFAULT_CACHE)."""
        return build_toolchain(outdir or os.path.join(WORK, "stages"), jobs, cache or DEFAULT_CACHE, stages=2).tools

    def replace(self, **kw):
        return dataclasses.replace(self, **kw)


class Cache:
    """One directory per result, created by rename.  `log` records (pass, hit) for tests and diagnostics."""

    def __init__(self, directory=None):
        self.path = directory or os.environ.get("BSD8000_CACHE") or os.path.join(WORK, "cache")
        self.log = []
        self.lock = threading.Lock()

    def _dir(self, key):
        return os.path.join(self.path, key[:2], key)

    def get(self, key, outputs):
        d = self._dir(key)
        try:
            return {n: _read(os.path.join(d, n)) for n in outputs}, _read(os.path.join(d, "messages")).decode("latin-1")
        except OSError:
            return None

    def put(self, key, files, messages):
        d = self._dir(key)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        tmp = tempfile.mkdtemp(dir=os.path.dirname(d), prefix="tmp.")
        for n, data in list(files.items()) + [("messages", messages.encode("latin-1"))]:
            with open(os.path.join(tmp, n), "wb") as f:
                f.write(data)
        try:
            os.rename(tmp, d)
        except OSError:                 # a parallel caller stored the same result
            shutil.rmtree(tmp, ignore_errors=True)

    def note(self, passname, hit):
        with self.lock:
            self.log.append((passname, hit))


DEFAULT_CACHE = Cache()


def run_guest(program, args, cwd, include=None, timeout=TIMEOUT, root=None, mounts=None, abi="mutos"):
    """Run a Z8001 program under m8krun with `cwd` as /w -> (status, output).  `root`: a directory above `cwd` to be seen
    as /w instead (the program starts in the matching directory below it); `mounts` {guest directory: host directory}.  Programs with separate I and D (E811,
    E831) and with overlays (E830) run with the memory model of the EM1024, all others (the seed tools) with that of the EM256.
    `abi`: the system call interface of the program."""
    with open(program, "rb") as f:
        magic = f.read(2)
    cmd = [m8krun.program()]
    if abi != "mutos":
        cmd += ["--abi", abi]
    elif magic not in (b"\xe8\x11", b"\xe8\x30", b"\xe8\x31"):
        cmd.append("--em256")
    cmd += ["-m", "/w=" + os.path.abspath(root or cwd)]
    for guest, host in sorted((mounts or {}).items()):
        cmd += ["-m", "%s=%s" % (guest, os.path.abspath(host))]
    if include:
        cmd += ["-m", "/usr/include=" + os.path.abspath(include)]
    cmd += ["--", os.path.abspath(program)] + list(args)
    with tempfile.TemporaryFile() as out:
        # in the process group of the caller: a signal to the group (Ctrl-C, timeout(1)) reaches the guest too
        p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        try:
            status = p.wait(timeout)
        except subprocess.TimeoutExpired:
            status = None
        finally:
            if p.poll() is None:
                p.terminate()               # m8krun passes this on to the guest processes and kills what stays
                try:
                    p.wait(15)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        out.seek(0)
        text = out.read(1 << 20).decode("latin-1")
    if status is None:
        text += "\ntimeout after %d s" % timeout
    return status, text


def _step(passname, program, args, files, outputs, cache, include=None, source=None, abi="mutos"):
    """Run one pass on `files` ({name: bytes}) -> ({output name: bytes}, messages)."""
    key = None
    if cache is not None:
        system = _tree(include, lambda n: True) if include else {}
        key = _sha(json.dumps([passname, _sha_file(program), _sha_file(m8krun.program()), list(args), list(outputs),
                               [(n, _sha(files[n])) for n in sorted(files)],
                               [(n, _sha(system[n])) for n in sorted(system)]]
                              + ([] if abi == "mutos" else [abi])).encode())
        found = cache.get(key, outputs)
        cache.note(passname, found is not None)
        if found:
            return found
    os.makedirs(os.path.join(WORK, "tmp"), exist_ok=True)
    with tempfile.TemporaryDirectory(dir=os.path.join(WORK, "tmp")) as d:
        for name, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
        status, messages = run_guest(program, args, d, include, abi=abi)
        if status != 0:
            raise ToolError(passname, status, messages, source)
        result = {}
        for name in outputs:
            path = os.path.join(d, name)
            if not os.path.isfile(path):
                raise ToolError(passname, status, "no output file %s\n%s" % (name, messages), source)
            result[name] = _read(path)
    if cache is not None:
        cache.put(key, result, messages)
    return result, messages


def preprocess_tree(source, out, tools, cwd, root, includes=(), defines=(), options=(), mounts=None):
    """Run tools.cpp (the 2.11BSD one) in the directory `cwd` of the tree `root`, where sources may include each other by
    relative names, with tools.include as /usr/include -> (out, messages).  Not cached."""
    outdir = os.path.dirname(os.path.abspath(out))
    os.makedirs(outdir, exist_ok=True)
    args = list(options) + ["-D" + d for d in defines] + ["-I" + d for d in includes] + [source, "/out/out.i"]
    # the guest has names of 14 characters: the output gets its real name afterwards
    with tempfile.TemporaryDirectory(dir=outdir) as tmp:
        status, messages = run_guest(tools.cpp, args, cwd, tools.include, root=root, abi=tools.abi,
                                     mounts=dict(mounts or {}, **{"/out": tmp}))
        if status != 0:
            raise ToolError("cpp", status, messages, source)
        os.replace(os.path.join(tmp, "out.i"), out)
    return out, messages


def _edit(files, edits):
    for name, changes in edits.items():
        if name not in files:
            continue
        for old, new in changes:
            count = files[name].count(old.encode("latin-1"))
            if count != 1:
                raise ToolError("bootstrap edit", None, "%s: text to replace found %d times, not once: %r" % (name, count, old))
            files[name] = files[name].replace(old.encode("latin-1"), new.encode("latin-1"))


def _guest_name(path, suffix):
    """the own file name if the guest can hold it (14 characters), else a short one"""
    n = os.path.basename(path)
    return n if len(n) <= 14 else "src" + suffix


@dataclasses.dataclass
class Result:
    path: str               # the file produced (for stop="c0": the first temporary file)
    messages: str           # output of all passes (warnings)
    strings: str = None     # stop="c0": the second temporary file


def compile(source, outdir, tools=None, opt=False, defines=(), includes=(), stop="o", edits=None, c0_options=(),
            cache=DEFAULT_CACHE):
    """Compile SOURCE (.c, .i: preprocessed C, or .s) into `outdir`.  stop: "i" preprocess, "c0" first pass only (NAME.t1, NAME.t2),
    "s" assembler, "o" object.  `edits` maps a file name to [(old, new)] changes of the copy the passes see."""
    tools = tools or Toolset.seed()
    stem, suffix = os.path.splitext(os.path.basename(source))
    out = lambda ext: os.path.join(outdir, stem + ext)
    messages = []

    def step(passname, program, args, files, outputs, include=None):
        result, text = _step(passname, program, args, files, outputs, cache, include, source, tools.abi)
        messages.append(text)
        return result

    if suffix == ".s":                          # assembler; .i below: already preprocessed C
        if stop not in ("o", "s"):
            raise ToolError("driver", None, "stop=%r does not apply to assembler input" % stop, source)
        text = _read(source)
    else:
        if suffix == ".i":
            text = _read(source)
        else:
            name = _guest_name(source, ".c")
            here = os.path.dirname(os.path.abspath(source))
            files = {n: _read(os.path.join(here, n)) for n in sorted(os.listdir(here))
                     if n.endswith((".c", ".h")) and len(n) <= 64 and os.path.isfile(os.path.join(here, n))}
            for n, d in _tree(os.path.join(here, "sys"), lambda n: n.endswith(".h")).items():
                files["sys/" + n] = d
            files[name] = _read(source)
            # the options first: the getopt() of the 2.11BSD cpp stops at the first file name
            args = ["-D" + d for d in defines] + ["-I."]
            for k, directory in enumerate(includes):
                if not os.path.isdir(directory):
                    raise ToolError("driver", None, "no include directory " + directory, source)
                for n, d in _tree(directory, lambda n: n.endswith(".h")).items():
                    files["i%d/%s" % (k, n)] = d
                args.append("-Ii%d" % k)
            args += [name, "out.i"]
            if edits:
                _edit(files, edits)
            text = step("cpp", tools.cpp, args, files, ["out.i"], tools.include)["out.i"]
        if stop == "i":
            _write_atomic(out(".i"), text)
            return Result(out(".i"), "".join(messages))
        # c0 gets the name of the .i file only for its messages before the first line marker
        # c0 (c00.c) only recognizes "-u" as argv[1], ahead of the source file name
        before, after = (["-u"], [o for o in c0_options if o != "-u"]) if "-u" in c0_options else ([], list(c0_options))
        r = step("c0", tools.c0, before + ["q.i", "t1", "t2"] + after, {"q.i": text}, ["t1", "t2"])
        if stop == "c0":
            _write_atomic(out(".t1"), r["t1"])
            _write_atomic(out(".t2"), r["t2"])
            return Result(out(".t1"), "".join(messages), out(".t2"))
        text = step("c1", tools.c1, ["t1", "t2", "q.s"], r, ["q.s"])["q.s"]
        if opt:
            text = step("c2", tools.c2, ["q.s", "o.s"], {"q.s": text}, ["o.s"])["o.s"]
    if stop == "s":
        _write_atomic(out(".s"), text)
        return Result(out(".s"), "".join(messages))
    assemble = lambda t: step("as", tools.as_, ["-u", "-o", "a.o", "a.s"], {"a.s": t}, ["a.o"])["a.o"]
    try:
        obj = assemble(text)
    except ToolError as e:
        if tools.newas or "symbol table overflow" not in e.output:
            raise
        # The seed as holds too few symbols for a module like cpp.c: leave out the lines
        # "~name" that c1 writes for adb, which change nothing in text and data.
        obj = assemble(re.sub(rb"(?m)^~.*\n", b"", text))
    _write_atomic(out(".o"), obj)
    return Result(out(".o"), "".join(messages))


def host_preprocess(source, out, defines=(), includes=(), cwd=None):
    """The preprocessor of the host in traditional mode on `source` (relative to `cwd`), with the headers of `includes`
    only -> out.  Only for the bootstrap of cpp, which the seed cpp cannot process, and for comparisons."""
    cmd = ["cc", "-E", "-traditional-cpp", "-undef", "-nostdinc", "-w"] + ["-I" + d for d in includes]
    cmd += ["-D" + d for d in defines]
    r = subprocess.run(cmd + [source], cwd=cwd, capture_output=True)
    if r.returncode:
        raise ToolError("host cpp", r.returncode, r.stderr.decode("latin-1"), source)
    lines = []
    for line in r.stdout.split(b"\n"):
        if line.startswith(b"# "):              # gcc adds flags behind the file name
            # the names of the files of this tree relative to it: no host path in the preprocessed text
            line = b" ".join(line.split(b" ")[:3]).replace(b'"' + os.fsencode(env.ROOT + os.sep), b'"')
        lines.append(line)
    _write_atomic(out, b"\n".join(lines))
    return out


def include_tree():
    """usr/include of this tree with its symbolic links followed, as it would be installed: m8krun follows no link that
    leaves a mounted directory, and compile() copies none to directories.  -> path of a copy in work/, named by its
    contents.  A link to an absolute name below /usr/include means the file of this tree."""
    files = {}

    def walk(directory, prefix, seen):
        for n in sorted(os.listdir(directory)):
            path = os.path.join(directory, n)
            if os.path.islink(path) and os.readlink(path).startswith("/usr/include/"):
                path = os.path.join(INCLUDE, os.readlink(path)[len("/usr/include/"):])
            real = os.path.realpath(path)
            if os.path.isdir(real):
                if real not in seen:
                    walk(real, prefix + n + "/", seen | {real})
            elif os.path.isfile(real):
                files[prefix + n] = _read(real)

    walk(INCLUDE, "", {os.path.realpath(INCLUDE)})
    key = _sha(json.dumps([(n, _sha(d)) for n, d in sorted(files.items())]).encode())[:16]
    out = os.path.join(WORK, "include-" + key)
    if not os.path.isdir(out):
        os.makedirs(WORK, exist_ok=True)
        tmp = tempfile.mkdtemp(dir=WORK, prefix="include.tmp.")
        for n, d in files.items():
            os.makedirs(os.path.dirname(os.path.join(tmp, n)), exist_ok=True)
            with open(os.path.join(tmp, n), "wb") as f:
                f.write(d)
        try:
            os.rename(tmp, out)
        except OSError:                 # a parallel caller was faster
            shutil.rmtree(tmp, ignore_errors=True)
    return out


def cpp_includes(tools):
    """the -I directories of the build of cpp and cc"""
    return [CPP_HEADERS, tools.include, include_tree()]


def build_cpp(tools=None, outdir=None, edits=None, jobs=None, opt=True, cache=DEFAULT_CACHE, host=False, boot=None):
    """cpp of 2.11BSD for the Z8001, linked with separate I and D -> path of outdir/cpp.  `tools` must hold our c0, c1,
    c2 and helpers; the default builds them.  First the preprocessor of the host makes a bootstrap cpp (outdir/cpp0),
    which then preprocesses the sources of the result; host=True stops at the bootstrap one, boot=CPP uses that program
    instead of a bootstrap one.  `edits` maps a base name
    ("cpp.c", "token.c", "cpp.h") to [(old, new)] changes of the copy that is compiled (counter-checks of the tests);
    the bootstrap cpp is built without them."""
    if tools is None:
        t = Toolset.seed()
        tools = t.replace(c0=build_c0(t), c1=build_c1(t), c2=build_c2(t), helpers=build_helpers(t))
    outdir = outdir or os.path.join(WORK, "stage1")
    src = os.path.join(env.ROOT, "usr", "src")
    changes = dict(edits or {})
    for name, c in changes.items():
        _edit({name: _read(os.path.join(CPPDIR, name))}, {name: c})     # fail at once
    if not host and boot is None:
        boot = build_cpp(tools, outdir, jobs=jobs, opt=opt, cache=cache, host=True)
    sub = "obj-cpp0" if host else "obj-cpp"

    def module(name):
        source = os.path.join(src, name)
        where = os.path.join(outdir, sub, os.path.dirname(name))
        kw = dict(opt=opt, cache=cache)
        if host:
            stem = os.path.splitext(os.path.basename(name))[0]
            i = host_preprocess(os.path.basename(name), os.path.join(where, stem + ".i"), CPP_DEFINES,
                                [CPPDIR] + cpp_includes(tools), os.path.dirname(source))
            return compile(i, where, tools, **kw)
        return compile(source, where, tools.replace(cpp=boot), edits=changes, defines=CPP_DEFINES,
                       includes=[CPPDIR] + cpp_includes(tools), **kw)

    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        results = list(pool.map(module, CPP_MODULES))
    out = os.path.join(outdir, "cpp0" if host else "cpp")
    link([r.path for r in results], out, tools, separate=True, cache=cache)
    return out


def build_cc(tools=None, outdir=None, edits=None, opt=True, cache=DEFAULT_CACHE):
    """cc of 2.11BSD for the Z8001 (usr/src/bin/cc.c with -Dz8001), compiled with `tools` (default: stage 1) on the MUTOS
    seed libc and linked with separate I and D -> path of outdir/cc"""
    tools = tools or Toolset.stage1()
    outdir = outdir or os.path.join(WORK, "stage1")
    r = compile(os.path.join(env.ROOT, "usr", "src", "bin", "cc.c"), os.path.join(outdir, "obj-cc"), tools, opt=opt,
                cache=cache, edits=edits, defines=["z8001", "MUTOS_SEED"], includes=cpp_includes(tools))
    out = os.path.join(outdir, "cc")
    link([r.path], out, tools, separate=True, cache=cache)
    return out


# ---- the object file tools of 2.11BSD (plan M1.1), on the MUTOS seed libc

AR = os.path.join(SRC, "bin", "ar")
# what the tools take from the libc of 2.11BSD, relative to usr/src; lib/libc/z8001/seed holds what is missing
_LIB = {"nsym": "lib/libc/pdp/gen/nsym.c", "strtol": "lib/libc/stdlib/strtol.c", "bcopy": "lib/libc/gen/bcopy.c",
        "bcmp": "lib/libc/gen/bcmp.c", "bzero": "lib/libc/gen/bzero.c", "memset": "lib/libc/compat-sys5/memset.c",
        "getopt": "lib/libc/stdlib/getopt.c", "compat": "lib/libc/z8001/seed/compat.c", "fs": "lib/libc/z8001/seed/fs.c",
        "strerror": "lib/libc/z8001/seed/strerror.c", "strchr": "lib/libc/compat-sys5/strchr.c",
        "strrchr": "lib/libc/compat-sys5/strrchr.c", "printf": "lib/libc/z8001/seed/printf.c", "progname": "lib/libc/z8001/seed/progname.c"}


def _lib(*names):
    return tuple(_LIB[n] for n in names)


# program -> (its modules relative to usr/src, further -D)
TOOLS = {
    "ld": (("bin/ld/ld.c", "usr.lib/libvmf/vmf.c") + _lib("nsym", "strtol", "bcopy", "bcmp", "bzero", "memset", "compat",
                                                        "fs", "printf"), ("NUM_VM_PAGES=20",)),
    "nm": (("bin/nm/nm.c",) + _lib("nsym", "strtol", "bcopy", "bcmp"), ()),
    "ar": (tuple("bin/ar/%s.c" % n for n in ("append", "ar", "archive", "contents", "delete", "extract", "misc", "move",
                                             "print", "replace", "strmode"))
           + _lib("strtol", "bcopy", "bcmp", "getopt", "compat", "fs", "strerror", "progname",
                   "strchr", "strrchr", "printf"), ()),
    "ranlib": (("bin/ar/archive.c",) + tuple("usr.bin/ranlib/%s.c" % n for n in ("build", "misc", "ranlib", "touch"))
               + _lib("nsym", "strtol", "bcopy", "bcmp", "getopt", "compat", "fs", "strerror", "progname",
                   "strchr", "strrchr"), ()),
    "size": (("bin/size.c",) + _lib("nsym", "strerror"), ()),
    "strip": (("bin/strip.c",) + _lib("nsym", "compat", "fs"), ()),
    "as": (tuple("bin/as/z8001/as_%s.c" % n for n in ("y", "lex", "misc", "code", "main", "dir", "ini", "tab", "hash",
                                                     "data")), ()),
}
# nlist() of 2.11BSD and the offset functions it calls, for programs that use it
NLIST_MODULES = ("lib/libc/gen/nlist.c", _LIB["nsym"])


def format_headers():
    """a directory with the headers of this tree that the seed has in another form (a.out.h, ar.h) -> its path; it has
    to stand before the directory of the seed headers"""
    tree = include_tree()
    out = tree + "-format"
    if not os.path.isdir(out):
        tmp = tempfile.mkdtemp(dir=WORK, prefix="include.tmp.")
        for n in ("a.out.h", "ar.h"):
            shutil.copy(os.path.join(tree, n), os.path.join(tmp, n))
        try:
            os.rename(tmp, out)
        except OSError:                 # a parallel caller was faster
            shutil.rmtree(tmp, ignore_errors=True)
    return out


def tool_options(name, tools):
    """-> the defines and include directories for the modules of the tool `name`"""
    defines = ["z8001", "SEED_FS", 'PROGNAME="%s"' % name] + list(TOOLS.get(name, ((), ()))[1])
    return dict(defines=defines, includes=[format_headers()] + cpp_includes(tools) + [AR])


def build_modules(name, modules, tools, outdir, edits=None, jobs=None, stop="o", opt=True, cache=DEFAULT_CACHE):
    """compile the modules (relative to usr/src) with the options of the tool `name` -> [Result].  `edits` maps a base
    name ("ld.c", "exec.h" is not possible) to [(old, new)] changes of the copy that is compiled."""
    changes = dict(edits or {})
    for base, c in changes.items():
        if base.endswith(".h"):         # a header beside the modules
            found = [os.path.join(os.path.dirname(m), base) for m in modules]
            found = [h for h in found if os.path.isfile(os.path.join(SRC, h))]
        else:
            found = [m for m in modules if os.path.basename(m) == base]
        if not found:
            raise ToolError("driver", None, "no module %s in %s" % (base, name))
        _edit({base: _read(os.path.join(SRC, found[0]))}, {base: c})        # fail at once
    options = tool_options(name, tools)

    def module(m):
        here = {os.path.basename(m)} | {h for h in changes if h.endswith(".h")
                                        and os.path.isfile(os.path.join(SRC, os.path.dirname(m), h))}
        return compile(os.path.join(SRC, m), os.path.join(outdir, "obj-" + name, os.path.dirname(m)), tools,
                       opt=opt and m not in TOOLS_NO_OPT, stop=stop,
                       edits={b: changes[b] for b in here if b in changes} or None, cache=cache, **options)

    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        return list(pool.map(module, modules))


def build_tool(name, tools=None, outdir=None, edits=None, jobs=None, opt=True, cache=DEFAULT_CACHE):
    """one of TOOLS compiled with `tools` (default: stage 1) and linked with separate I and D by tools.ld (the seed one,
    or tools.newld) -> path of outdir/name"""
    tools = tools or Toolset.stage1()
    outdir = outdir or os.path.join(WORK, "stage1")
    results = build_modules(name, TOOLS[name][0], tools, outdir, edits, jobs, opt=opt, cache=cache)
    out = os.path.join(outdir, name)
    link([r.path for r in results], out, tools, separate=True, cache=cache)
    return out


def build_as(tools=None, outdir=None, edits=None, jobs=None, cache=DEFAULT_CACHE):
    """the as of BSD 8000 (usr/src/bin/as/z8001) -> path of outdir/as.  It needs tools.newld; for Toolset.as_ set
    newas=True with it."""
    return build_tool("as", tools, outdir, edits, jobs, cache=cache)


def build_ld(tools=None, outdir=None, edits=None, jobs=None, cache=DEFAULT_CACHE):
    """the ld of 2.11BSD for Toolset.newld -> path of outdir/ld"""
    return build_tool("ld", tools, outdir, edits, jobs, cache=cache)


def build_nlist(tools=None, outdir=None, jobs=None, cache=DEFAULT_CACHE):
    """nlist() of 2.11BSD -> [objects] to link into a program, ahead of the libc"""
    tools = tools or Toolset.stage1()
    outdir = outdir or os.path.join(WORK, "stage1")
    return [r.path for r in build_modules("nlist", NLIST_MODULES, tools, outdir, jobs=jobs, cache=cache)]


def default_jobs():
    return min(4, os.cpu_count() or 1)


def compile_many(sources, outdir, tools=None, jobs=None, **kw):
    """compile() of independent sources in parallel -> [Result] in the order of `sources`."""
    tools = tools or Toolset.seed()
    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        futures = [pool.submit(compile, s, outdir, tools, **kw) for s in sources]
        return [f.result() for f in futures]


def link(objects, out, tools=None, separate=False, strip=False, cache=DEFAULT_CACHE):
    """Link OBJECTS (.o and .a, in this order; -Z and -Y of ld may stand between them) with crt0 and libc into OUT."""
    tools = tools or Toolset.seed()
    if tools.newas and not tools.newld:
        raise ToolError("driver", None, "the objects of the new as need the new ld", out)
    files = {"crt0.o": _read(tools.crt0), "libc.a": _read(tools.libc)}
    libs = ["libc.a"]
    if tools.helpers:
        files["libz.a"] = _read(tools.helpers)
        libs.insert(0, "libz.a")
    names = []
    for k, path in enumerate(objects):
        if path.startswith("-"):            # an option of ld (-Z, -Y) at this place
            names.append(path)
            continue
        n = _guest_name(path, ".o")
        if n in files:
            n = "%d%s" % (k, os.path.splitext(path)[1])
        files[n] = _read(path)
        names.append(n)
    args = ["-X"] + (["-i"] if separate else []) + (["-s"] if strip else []) + ["-o", "a.out", "crt0.o"] + names + libs
    if tools.newld:
        # the start file, the library and whatever the seed as made have symbols of 8 characters; the names that are
        # longer are given by the table
        names = objconv.read_table(LONGNAMES)
        files = {n: d if d.startswith(aout.ARMAG) or objconv.is_new(d) else objconv.convert(d, names)
                 for n, d in files.items()}
    result, messages = _step("ld", tools.newld or tools.ld, args, files, ["a.out"], cache, source=out, abi=tools.abi)
    if "ndefined" in messages:
        raise ToolError("ld", 0, messages, out)
    _write_atomic(out, result["a.out"], 0o755)
    return Result(out, messages)


def sizes(program):
    """-> (text, data, bss) from the a.out header."""
    head = _read(program)[:8]
    return tuple(int.from_bytes(head[i:i + 2], "big") for i in (2, 4, 6))


# characters of a symbol that the seed as and ld keep, the leading "_" included (c1, the new as and ld keep 32)
NAME_LENGTH = 8


def name_collisions(intermediates, length=NAME_LENGTH):
    """Intermediate files of c0 (NAME.t1) of one program -> [(cut name, [full names])] of the external names that are
    different but equal after the cut to `length` characters."""
    names = {}
    for path in intermediates:
        for r in ircode.decode(_read(path)):
            if r[0] in ("SYMDEF", "RLABEL"):
                name = r[1]
            elif r[0] == "CSPACE":
                name = r[1]
            elif r[0] == "NAME" and r[2] == ircode.EXTERN:
                name = r[3]
            else:
                continue
            if name:
                names.setdefault(name[:length], set()).add(name)
    return sorted((cut, sorted(full)) for cut, full in names.items() if len(full) > 1)


def bootstrap_edits(tools, edits):
    """a copy of `edits` without those that only the c0 of the seed needs, when tools.c0 is another one"""
    seed = _sha_file(tools.c0) == SEED_SHA256["lib/c0"]
    return {n: list(v) for n, v in edits.items() if seed or n not in SEED_C0_ONLY}


def build_c0(tools=None, outdir=None, edits=None, jobs=None, opt=True, cache=DEFAULT_CACHE, z8001=True):
    """c0 of 2.11BSD compiled with `tools` (default: seed) and linked with separate I and D -> path of outdir/c0.
    `edits` are further changes of the copied sources (used for the counter-checks of the tests); z8001=False builds the
    c0 that generates code for the PDP-11 (for comparisons)."""
    tools = tools or Toolset.seed()
    outdir = outdir or os.path.join(WORK, "stage1" if z8001 else "stage1-pdp11")
    changes = bootstrap_edits(tools, BOOTSTRAP_EDITS)
    for n, v in list((edits or {}).items()) + ([] if z8001 else list(PDP11_EDITS.items())):
        changes.setdefault(n, []).extend(v)
    for name, c in changes.items():
        path = os.path.join(CCOM, name)
        _edit({name: _read(path)}, {name: c})       # fail at once, also for a file that is not a module
    objects = os.path.join(outdir, "obj")
    results = compile_many([os.path.join(CCOM, m) for m in C0_MODULES] + [MEMSET], objects, tools, jobs=jobs, opt=opt,
                           edits=changes, cache=cache, defines=["z8001"] if z8001 else [])
    out = os.path.join(outdir, "c0")
    link([r.path for r in results], out, tools, separate=True, cache=cache)
    return out


def archive(members):
    """[(name, contents)] -> an archive of the MUTOS `ar` format (V7: 16 bit magic, big-endian header), with no times
    or owners, so that it depends on the members only"""
    out = [AR_MAGIC]
    for name, data in members:
        out.append(name.encode("ascii").ljust(14, b"\0")[:14] + bytes(4) + bytes(2) + (0o100644).to_bytes(2, "big")
                   + len(data).to_bytes(4, "big") + data + bytes(len(data) & 1))
    return b"".join(out)


def build_helpers(tools=None, outdir=None, cache=DEFAULT_CACHE, edits=None):
    """the run-time routines of our c1 (usr/src/lib/libc/z8001/crt, and HELPERS_MORE) as an archive -> path of outdir/libz.a.  `edits`
    maps a file name to [(old, new)] changes of the copy that is assembled (for the counter-checks of the tests)."""
    tools = tools or Toolset.seed()
    outdir = outdir or os.path.join(WORK, "stage1")
    sources = sorted(os.path.join(HELPERS, n) for n in os.listdir(HELPERS) if n.endswith(".s")) + list(HELPERS_MORE)
    unknown = set(edits or {}) - {os.path.basename(s) for s in sources}
    if unknown:
        raise ToolError("driver", None, "no helper source %s" % sorted(unknown), HELPERS)
    results = []
    for s in sources:
        name = os.path.basename(s)
        if edits and name in edits:
            text = {name: _read(s)}
            _edit(text, {name: edits[name]})
            s = os.path.join(outdir, "gen-edit", name)
            _write_atomic(s, text[name])
        results.append(compile(s, os.path.join(outdir, "objz"), tools, cache=cache))
    out = os.path.join(outdir, "libz.a")
    _write_atomic(out, archive([(os.path.basename(r.path), _read(r.path)) for r in results]))
    return out


# ---- the libc of 2.11BSD for the Z8001 (plan M1.6), doc/libc.md

# the machine of the libc: lib/libc/z8001 stands where lib/libc/pdp stands on the PDP-11
MACHINE = "z8001"
# ALL of lib/libc/Makefile (in its order), then the host lookup of HOSTLOOKUP=named
LIBC_PARTS = ("gen", "inet", "net", "ns", "stdio", "stdlib", "string", MACHINE, "compat-4.1", "compat-sys5",
              "compat-43", "net/named")
MACHINE_PARTS = ("crt", "gen", "net", "sys")        # ${MACHINE} of the Makefile; csu is linked ahead, not a member
# "ar ma POSITION libc.a FILE": move FILE behind POSITION (lib/libc/Makefile: findfp, exit, fakcu; pfcom, vfprintf,
# fpfcom).  vfscanf and its empty fsfloat stand between pfcom and vfprintf, so that a program with floating point has
# __sfloat of pfcom.o before the empty one is looked at.
LIBC_MOVES = (("findfp.o", "exit.o"), ("exit.o", "fakcu.o"), ("pfcom.o", "vfscanf.o"), ("vfscanf.o", "fsfloat.o"),
              ("fsfloat.o", "vfprintf.o"), ("vfprintf.o", "fpfcom.o"))


def makefile_objects(path, variable="OBJS"):
    """the objects (without ".o") that `variable` of a Makefile names, ${OTHER} expanded"""
    with open(path, encoding="latin-1") as f:
        text = f.read().replace("\\\n", " ")
    values = dict(re.findall(r"(?m)^([A-Z0-9_]+)[ \t]*=[ \t]*(.*)$", text))

    def expand(v, seen=()):
        return re.sub(r"\$\{(\w+)\}", lambda m: expand(values[m.group(1)], seen) if m.group(1) not in seen else "",
                      v)

    return [w[:-2] for w in expand(values.get(variable, "")).split() if w.endswith(".o")]


def syscall_numbers():
    """{name: number} of <syscall.h>"""
    with open(os.path.join(INCLUDE, "syscall.h"), encoding="latin-1") as f:
        return {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^#define\s+SYS_(\w+)\s+(\d+)", f.read())}


# what follows the call: NORM and LONG return r2 (rr2) with C set on an error, ERROR always fails, NOERROR never
STUB_EXIT = {"norm": ("jp\tc,x_error", "ret"), "error": ("jp\tx_error",), "noerror": ("ret",)}
STUB_KINDS = (("NORM1", "norm"), ("NORM2", "norm"), ("SIGRET", "norm"), ("LONG", "norm"), ("ERROR", "error"),
              ("NOERROR", "noerror"))


def syscall_stubs():
    """[(name, assembler text)] of the stubs that are not written by hand (lib/libc/z8001/sys/Makefile)"""
    makefile = os.path.join(Z8001LIB, "sys", "Makefile")
    numbers = syscall_numbers()
    out = []
    for variable, kind in STUB_KINDS:
        for name in makefile_objects(makefile, variable):
            if name not in numbers:
                raise ToolError("libc", None, "no SYS_%s in syscall.h" % name, makefile)
            c = "_" + name
            external = "X\tx_error\tPR\n" if kind != "noerror" else ""
            body = "".join("\t%s\n" % line for line in ("sc\t#%%%X" % numbers[name],) + STUB_EXIT[kind])
            out.append((name, "! SYSCALL(%s,%s) !\n%s_ module\n$NONSEGMENTED\nconstant\n\tG\t:= global\n\tE\t:= entry\n"
                        "\tPR\t:= procedure\n\tX\t:= external\n%sG\t%s\tPR\nE\n%s:\n%send %s\nend %s_\n"
                        % (name, kind, name, external, c, c, body, c, name)))
    return out


def libc_sources():
    """-> [(member name without ".o", part, source path or None for a generated stub, assembler text of a stub)] in the
    order of LIBC_PARTS and their Makefiles.  A file of lib/libc/z8001 stands for the one of the same name."""
    out = []

    def find(dirs, name):
        for d in dirs:
            for suffix in (".c", ".s"):
                path = os.path.join(LIBC, d, name + suffix)
                if suffix == ".s" and d.startswith("pdp"):
                    continue
                if os.path.isfile(path):
                    return path
        raise ToolError("libc", None, "no source for %s.o" % name, os.path.join(LIBC, dirs[-1]))

    stubs = dict(syscall_stubs())
    for part in LIBC_PARTS:
        if part == MACHINE:
            for sub in MACHINE_PARTS:
                makefile = os.path.join(Z8001LIB, sub, "Makefile")
                if sub == "sys":
                    names = makefile_objects(makefile, "PDPOBJS") + list(stubs)
                else:
                    names = makefile_objects(makefile)
                dirs = [MACHINE + "/" + sub]
                if sub == "gen":
                    dirs += ["gen", "pdp/gen", "compat-sys5"]
                for n in names:
                    if sub == "sys" and n in stubs:
                        out.append((n, MACHINE + "/sys", None, stubs[n]))
                    else:
                        out.append((n, MACHINE + "/" + sub, find(dirs, n), None))
            continue
        names = makefile_objects(os.path.join(LIBC, part, "Makefile"))
        own = os.path.join(Z8001LIB, part, "Makefile")
        if part not in MACHINE_PARTS and os.path.isfile(own):
            names += [n for n in makefile_objects(own) if n not in names]
        for n in names:
            out.append((n, part, find([MACHINE + "/" + part, part], n), None))
    # net/Makefile names rcmd.o twice: a member is there once.  The same name from two directories would be an error.
    unique, seen = [], {}
    for item in out:
        name, part = item[0], item[1]
        if name not in seen:
            seen[name] = part
            unique.append(item)
        elif seen[name] != part:
            raise ToolError("libc", None, "%s.o twice: %s and %s" % (name, seen[name], part), item[2])
    return unique


def lorder(members):
    """[(name, object bytes)] -> the same ordered as "lorder | tsort" orders them: a member stands before those that
    define what it uses (as far as there is no cycle); else the order given"""
    info = []
    for name, data in members:
        o = aout.read(data)
        refs = {s.name for s in o.symbols if s.type == aout.N_EXT | aout.N_UNDF and not s.value}
        info.append((name, data, refs, set(aout.defined(data))))
    definer = {}
    for k, (_, _, _, defs) in enumerate(info):
        for d in defs:
            definer.setdefault(d, k)
    graph = [sorted({definer[r] for r in refs if r in definer and definer[r] != k})
             for k, (_, _, refs, _) in enumerate(info)]
    # strongly connected components (Tarjan, without recursion); they come out definers first
    index, low, stack, on, order, counter = {}, {}, [], set(), [], 0
    for root in range(len(info)):
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on.add(v)
            for j in range(i, len(graph[v])):
                w = graph[v][j]
                if w not in index:
                    work.append((v, j + 1))
                    work.append((w, 0))
                    break
                if w in on:
                    low[v] = min(low[v], index[w])
            else:
                if low[v] == index[v]:
                    group = []
                    while True:
                        w = stack.pop()
                        on.discard(w)
                        group.append(w)
                        if w == v:
                            break
                    order.append(sorted(group))
                if work:
                    u = work[-1][0]
                    low[u] = min(low[u], low[v])
    return [members[k] for group in reversed(order) for k in group]


def move_behind(members, position, name):
    """"ar ma position archive name" on a [(name, data)]"""
    out = [m for m in members if m[0] != name]
    moved = [m for m in members if m[0] == name]
    if not moved:
        raise ToolError("libc", None, "no member " + name)
    at = [m[0] for m in out].index(position)
    return out[:at + 1] + moved + out[at + 1:]


@dataclasses.dataclass
class Libc:
    crt0: str
    libc: str
    members: list       # [(member name, object path)] in the order of the archive
    mcrt0: str = None   # the run-time start of "cc -p" instead of crt0


def build_libc(tools=None, outdir=None, edits=None, jobs=None, opt=True, cache=DEFAULT_CACHE, leave_out=()):
    """the libc of 2.11BSD for the Z8001 -> Libc(crt0.o, libc.a).  `tools`: stage 1 with the headers of this tree
    (default).  `edits` maps a source path relative to lib/libc ("stdio/vfprintf.c", "z8001/sys/fork.s") to
    [(old, new)] changes of the copy that is compiled (counter-checks of the tests); `leave_out` names members."""
    tools = tools or Toolset.stage1(include=include_tree())
    outdir = outdir or os.path.join(WORK, "stage1", "libc")
    changes = dict(edits or {})
    for name, c in changes.items():
        _edit({name: _read(os.path.join(LIBC, name))}, {name: c})       # fail at once

    def one(part, name, path, stub):
        where = os.path.join(outdir, "obj", part)
        if stub is not None:
            path = os.path.join(outdir, "stubs", name + ".s")
            _write_atomic(path, stub.encode("ascii"))
        rel = os.path.relpath(path, LIBC)
        if rel in changes:
            text = {rel: _read(path)}
            _edit(text, {rel: changes[rel]})
            path = os.path.join(outdir, "edit", rel)
            _write_atomic(path, text[rel])
            origin = os.path.join(LIBC, os.path.dirname(rel))
            for n in os.listdir(origin):        # headers beside it
                if n.endswith(".h"):
                    _write_atomic(os.path.join(os.path.dirname(path), n), _read(os.path.join(origin, n)))
        includes = [os.path.join(LIBC, "stdio")] if part == MACHINE + "/stdio" or rel.startswith("z8001/stdio") else []
        return compile(path, where, tools, opt=opt, defines=[] if path.endswith(".s") else ["z8001"],
                       includes=includes, cache=cache).path

    sources = libc_sources()
    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        objects = list(pool.map(lambda i: (i[0], one(i[1], i[0], i[2], i[3])), sources))
    paths = dict(objects)
    # pfcom.o of the real floating point printing also defines fltused, and holds that of scanf
    extra = [one("stdio", "fltused", os.path.join(Z8001LIB, "stdio", "fltused.s"), None),
             one("stdio", "sfloat", os.path.join(Z8001LIB, "stdio", "sfloat.c"), None)]
    files = {"pfcom.o": _read(paths["pfcom"]), "fltused.o": _read(extra[0]), "sfloat.o": _read(extra[1])}
    merged, messages = _step("ld", tools.newld or tools.ld, ["-r", "-o", "a.out", "pfcom.o", "fltused.o", "sfloat.o"],
                             files, ["a.out"], cache, source="pfcom.o", abi=tools.abi)
    if "ndefined" in messages:
        raise ToolError("ld", 0, messages, "pfcom.o")
    paths["pfcom"] = os.path.join(outdir, "obj", "stdio", "pfcom-all.o")
    _write_atomic(paths["pfcom"], merged["a.out"])
    members = [(n + ".o", paths[n]) for n, _ in objects if n + ".o" not in leave_out]
    data = lorder([(n, _read(p)) for n, p in members])
    present = {n for n, _ in data}
    for position, name in LIBC_MOVES:
        if position in present and name in present:
            data = move_behind(data, position, name)
    archive_ = aout.write_archive([aout.Member(n, d) for n, d in data], ranlib=True)
    lib = os.path.join(outdir, "libc.a")
    _write_atomic(lib, archive_)
    crt0 = compile(os.path.join(Z8001LIB, "csu", "crt0.s"), os.path.join(outdir, "obj", "csu"), tools, cache=cache).path
    # the run-time start of "cc -p": mcrt0.s, mcount.s and mon.c in one relocatable object (pdp/csu/Makefile)
    csu = os.path.join(outdir, "obj", "csu")
    parts = [compile(os.path.join(Z8001LIB, "csu", n), csu, tools, cache=cache, opt=opt and n.endswith(".c"),
                     defines=["z8001"] if n.endswith(".c") else []).path for n in ("mcrt0.s", "mcount.s", "mon.c")]
    files = {os.path.basename(p): _read(p) for p in parts}
    merged, messages = _step("ld", tools.newld or tools.ld, ["-r", "-o", "a.out"] + list(files), files, ["a.out"], cache,
                             source="mcrt0.o", abi=tools.abi)
    mcrt0 = os.path.join(outdir, "mcrt0.o")
    _write_atomic(mcrt0, merged["a.out"])
    order = dict(members)
    return Libc(crt0, lib, [(n, order[n]) for n, _ in data], mcrt0)


def build_c1(tools=None, outdir=None, edits=None, jobs=None, opt=True, cache=DEFAULT_CACHE):
    """c1 for the Z8001 (usr/src/lib/ccom: the PL500 files with -Dz8001 and those in z8001/) compiled with `tools`
    (default: seed) and linked with separate I and D -> path of outdir/c1.  `edits` maps a file name relative to ccom
    ("c12.c", "c1.h", "z8001/c10.c", "z8001/table.s") to [(old, new)] changes of the copy that is compiled (for the
    counter-checks of the tests)."""
    tools = tools or Toolset.seed()
    outdir = outdir or os.path.join(WORK, "stage1")
    changes = bootstrap_edits(tools, C1_BOOTSTRAP_EDITS)
    for n, v in (edits or {}).items():
        changes.setdefault(n, []).extend(v)
    changes_atof = {"atof.c": changes.pop("atof.c")} if "atof.c" in changes else None
    for name, c in changes.items():
        path = os.path.join(CCOM, name)
        _edit({name: _read(path)}, {name: c})       # fail at once, also for a file that is not a module
    table = {"z8001/table.s": _read(os.path.join(C1DIR, "table.s"))}
    _edit(table, {n: c for n, c in changes.items() if n in table})
    generated = os.path.join(outdir, "gen", "table_z8k.s")
    _write_atomic(generated, cvopt.convert(table["z8001/table.s"].decode("ascii"), data_strings=True).encode("ascii"))
    objects = os.path.join(outdir, "obj1")

    def module(name):
        sub, base = os.path.split(name)
        e = {base: changes[name]} if name in changes else {}
        if "c1.h" in changes:
            e["i0/c1.h" if sub else "c1.h"] = changes["c1.h"]
        return compile(os.path.join(CCOM, name), os.path.join(objects, sub), tools, opt=opt and name not in C1_NO_OPT,
                       edits=e, cache=cache, defines=["z8001"], includes=[CCOM] if sub else [])

    names = list(C1_MODULES) + ["z8001/" + m for m in C1_Z8001]
    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        results = list(pool.map(module, names))
    results.append(compile(generated, objects, tools, cache=cache))
    results.append(compile(C1_ATOF, os.path.join(objects, "libc"), tools, opt=opt, edits=changes_atof, cache=cache))
    out = os.path.join(outdir, "c1")
    link([r.path for r in results], out, tools, separate=True, cache=cache)
    return out


def build_c2(tools=None, outdir=None, edits=None, jobs=None, opt=False, cache=DEFAULT_CACHE):
    """c2 for the Z8001 (usr/src/lib/c2: c20.c with -Dz8001 and z8001/c21.c, c22.c) compiled with `tools` (default: seed; by
    default without the optimizer) and linked with separate I and D -> path of outdir/c2.  `edits` maps a file name
    relative to c2 ("c20.c", "c2.h", "z8001/c21.c") to [(old, new)] changes of the copy that is compiled."""
    tools = tools or Toolset.seed()
    outdir = outdir or os.path.join(WORK, "stage1")
    changes = dict(edits or {})
    for name, c in changes.items():
        path = os.path.join(C2DIR, name)
        _edit({name: _read(path)}, {name: c})       # fail at once, also for a file that is not a module
    objects = os.path.join(outdir, "obj2")

    def module(name):
        sub, base = os.path.split(name)
        e = {base: changes[name]} if name in changes else {}
        if "c2.h" in changes:
            e["i0/c2.h" if sub else "c2.h"] = changes["c2.h"]
        return compile(os.path.join(C2DIR, name), os.path.join(objects, sub), tools, opt=opt, edits=e, cache=cache,
                       defines=["z8001"], includes=[C2DIR] if sub else [])

    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        results = list(pool.map(module, C2_MODULES))
    out = os.path.join(outdir, "c2")
    link([r.path for r in results], out, tools, separate=True, cache=cache)
    return out


# ---- the self-built tool chain (plan M1.4), doc/toolchain.md: stage 2 and 3 are the same sources compiled by the stage
# before, linked with the libc of 2.11BSD, and run under m8krun --abi bsd.  Nothing of the seed libc is in them.

# program -> (modules relative to usr/src, -D beyond z8001, include directories relative to usr/src); c1 is built apart
NATIVE = {
    "cpp": (("lib/cpp/cpp.c", "lib/cpp/cpc.c", "lib/cpp/token.c", "usr.lib/libvmf/vmf.c"),
            ("LIBVMF=1", "NVMPGS=12"), ("lib/cpp",)),
    "cc": (("bin/cc.c",), (), ()),
    "c0": (tuple("lib/ccom/" + m for m in C0_MODULES), (), ()),
    "c1": (tuple("lib/ccom/" + m for m in C1_MODULES) + tuple("lib/ccom/z8001/" + m for m in C1_Z8001), (), ("lib/ccom",)),
    "c2": (tuple("lib/c2/" + m for m in C2_MODULES), (), ("lib/c2",)),
    "as": (TOOLS["as"][0], (), ()),
    "ld": (("bin/ld/ld.c", "usr.lib/libvmf/vmf.c"), ("NUM_VM_PAGES=20",), ("bin/ar",)),
    "nm": (("bin/nm/nm.c",), (), ("bin/ar",)),
    "ar": (tuple(m for m in TOOLS["ar"][0] if m.startswith("bin/ar/")), (), ("bin/ar",)),
    "ranlib": (tuple(m for m in TOOLS["ranlib"][0] if not m.startswith("lib/")), (), ("bin/ar",)),
    "size": (("bin/size.c",), (), ()),
    "strip": (("bin/strip.c",), (), ()),
    # writes the message file of strerror(), /etc/syserrlst, from the table of liberrlst
    "mkerrlst": (("usr.bin/mkerrlst/mkerrlst.c", "usr.lib/liberrlst/errlst.c"), (), ()),
}
# where the programs and libraries go, as in 2.11BSD
LAYOUT = {"cc": "bin/cc", "as": "bin/as", "ld": "bin/ld", "nm": "bin/nm", "ar": "bin/ar", "size": "bin/size",
          "strip": "bin/strip", "ranlib": "usr/bin/ranlib", "cpp": "lib/cpp", "c0": "lib/c0", "c1": "lib/c1",
          "c2": "lib/c2", "mkerrlst": "usr/bin/mkerrlst", "crt0.o": "lib/crt0.o", "mcrt0.o": "lib/mcrt0.o",
          "libc.a": "lib/libc.a", "syserrlst": "etc/syserrlst"}
LIBRARIES = ("crt0.o", "mcrt0.o", "libc.a", "syserrlst")          # not programs


def native_modules(name):
    """-> [(source relative to usr/src, further -D, include directories)] of the program `name`"""
    modules, defines, includes = NATIVE[name]
    return [(m, list(defines), [os.path.join(SRC, d) for d in includes]
             if not (name == "c1" and "/z8001/" not in m) else []) for m in modules]


def build_native(name, tools, libc, outdir, edits=None, jobs=None, cache=DEFAULT_CACHE):
    """the program `name` of NATIVE compiled and assembled with `tools` and linked by their ld with `libc` (a Libc)
    -> path of outdir/name.  tools.include must be include_tree().  `edits` maps a source path relative to usr/src to
    [(old, new)] changes of the copy that is compiled (counter-checks of the tests)."""
    changes = dict(edits or {})
    modules = native_modules(name)
    unknown = set(changes) - {m for m, _, _ in modules}
    if unknown:
        raise ToolError("driver", None, "no module %s in %s" % (sorted(unknown), name))
    for n, c in changes.items():
        _edit({n: _read(os.path.join(SRC, n))}, {n: c})     # fail at once

    def module(item):
        source, defines, includes = item
        base = os.path.basename(source)
        return compile(os.path.join(SRC, source), os.path.join(outdir, "obj-" + name, os.path.dirname(source)), tools,
                       opt=source not in TOOLS_NO_OPT, defines=["z8001"] + defines, includes=includes,
                       edits={base: changes[source]} if source in changes else None, cache=cache).path

    with concurrent.futures.ThreadPoolExecutor(jobs or default_jobs()) as pool:
        objects = list(pool.map(module, modules))
    if name == "c1":            # the code templates, converted on the host
        table = _read(os.path.join(C1DIR, "table.s")).decode("ascii")
        generated = os.path.join(outdir, "gen", "table_z8k.s")
        _write_atomic(generated, cvopt.convert(table, data_strings=True).encode("ascii"))
        objects.append(compile(generated, os.path.join(outdir, "obj-c1"), tools, cache=cache).path)
    out = os.path.join(outdir, name)
    link(objects, out, tools.replace(crt0=libc.crt0, libc=libc.libc, helpers=None), separate=True, cache=cache)
    return out


def build_stage(tools, libc, outdir, edits=None, jobs=None, cache=DEFAULT_CACHE):
    """all programs of NATIVE -> {name: path}; `edits` maps a program name to the edits of build_native"""
    unknown = set(edits or {}) - set(NATIVE)
    if unknown:
        raise ToolError("driver", None, "no program %s" % sorted(unknown))
    return {name: build_native(name, tools, libc, outdir, (edits or {}).get(name), jobs, cache) for name in NATIVE}


def stage_toolset(tools, programs, libc):
    """the Toolset of the programs of build_stage, linking with `libc`; `tools` gives the include directory"""
    return Toolset(cpp=programs["cpp"], c0=programs["c0"], c1=programs["c1"], c2=programs["c2"], as_=programs["as"],
                   ld=programs["ld"], newld=programs["ld"], newas=True, crt0=libc.crt0, libc=libc.libc,
                   include=tools.include, abi="bsd")


def error_messages(mkerrlst, outdir):
    """run `mkerrlst` (a program of a stage) -> the path of outdir/syserrlst, the message file of strerror()"""
    os.makedirs(outdir, exist_ok=True)
    status, messages = run_guest(mkerrlst, ["-o", "syserrlst"], outdir, abi="bsd")
    if status != 0:
        raise ToolError("mkerrlst", status, messages)
    return os.path.join(outdir, "syserrlst")


def stage_files(programs, libc):
    """{name: path} of everything a stage consists of"""
    return dict(programs, **{"crt0.o": libc.crt0, "mcrt0.o": libc.mcrt0, "libc.a": libc.libc,
                             "syserrlst": error_messages(programs["mkerrlst"],
                                                         os.path.dirname(programs["mkerrlst"]))})


@dataclasses.dataclass
class Toolchain:
    stage2: dict            # {name: path}
    stage3: dict
    differences: list       # names that differ between stage 2 and stage 3
    tools: Toolset          # the Toolset of stage 2


def build_toolchain(outdir, jobs=None, cache=DEFAULT_CACHE, edits=None, stages=3):
    """stage 1 (seed), 2 and 3 below `outdir` -> Toolchain.  stages=2 stops after stage 2 (stage3 and differences
    empty).  `edits` maps 2 or 3 to the edits of build_stage for that stage (counter-checks)."""
    edits = edits or {}
    include = include_tree()
    first = Toolset.stage1(include=include, outdir=os.path.join(outdir, "stage1"), jobs=jobs, cache=cache)
    libc1 = build_libc(first, os.path.join(outdir, "stage1", "libc"), jobs=jobs, cache=cache)
    programs2 = build_stage(first, libc1, os.path.join(outdir, "stage2"), edits.get(2), jobs, cache)
    second = stage_toolset(first, programs2, libc1)
    files2 = stage_files(programs2, libc1)
    if stages == 2:
        return Toolchain(files2, {}, [], second)
    libc2 = build_libc(second, os.path.join(outdir, "stage2", "libc"), jobs=jobs, cache=cache)
    programs3 = build_stage(second, libc2, os.path.join(outdir, "stage3"), edits.get(3), jobs, cache)
    files3 = stage_files(programs3, libc2)
    differences = [n for n in LAYOUT if _read(files2[n]) != _read(files3[n])]
    return Toolchain(files2, files3, differences, second)


def program_sizes(name, path):
    """-> "text data bss" of a program, "-" for a library or start file"""
    return "%6d %6d %6d" % sizes(path) if name not in LIBRARIES else "%6s %6s %6s" % ("-", "-", "-")


def toolchain_report(chain):
    """the summary of a Toolchain: names, sizes, sha256"""
    lines = ["stage 2 == stage 3: %s" % ("yes" if not chain.differences else "NO, differ: " + " ".join(chain.differences)),
             "%-15s %6s %6s %6s %8s  sha256" % ("file", "text", "data", "bss", "bytes")]
    for name, where in LAYOUT.items():
        path = chain.stage2[name]
        data = _read(path)
        lines.append("%-15s %s %8d  %s" % (where, program_sizes(name, path), len(data), _sha(data)))
    return "\n".join(lines) + "\n"


def install(chain, outdir):
    """stage 2 (equal to stage 3) as a root directory of the guest: LAYOUT, usr/include, tmp"""
    for name, where in LAYOUT.items():
        _write_atomic(os.path.join(outdir, where), _read(chain.stage2[name]),
                      0o644 if name in LIBRARIES else 0o755)
    for n, data in _tree(chain.tools.include, lambda n: True).items():
        _write_atomic(os.path.join(outdir, "usr", "include", n), data)
    for d in ("tmp", os.path.join("usr", "lib")):
        os.makedirs(os.path.join(outdir, d), exist_ok=True)


def toolchain(outdir, jobs=None, cache=DEFAULT_CACHE, edits=None):
    """build, compare, install and report -> (exit status, summary); nothing is installed when the stages differ.
    Everything built lies below outdir/build, the summary in outdir/toolchain.txt."""
    chain = build_toolchain(os.path.join(outdir, "build"), jobs, cache, edits)
    text = toolchain_report(chain)
    if not chain.differences:
        install(chain, outdir)
    _write_atomic(os.path.join(outdir, "toolchain.txt"), text.encode("ascii"))
    return (1 if chain.differences else 0), text


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tc.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    p = sub.add_parser("toolchain")
    p.add_argument("-o", dest="outdir", default=os.path.join(WORK, "toolchain"), help="default: work/toolchain")
    p.add_argument("-j", type=int, dest="jobs")
    p.add_argument("--no-cache", action="store_true", help="compile everything, read and write no cache")
    p = sub.add_parser("libc")
    p.add_argument("-j", type=int, dest="jobs")
    for name in TOOLS:
        p = sub.add_parser(name)
        p.add_argument("-j", type=int, dest="jobs")
    for name in ("cpp", "c0", "c1", "c2"):
        p = sub.add_parser(name)
        p.add_argument("-j", type=int, dest="jobs")
    p = sub.add_parser("cc")
    p.add_argument("-O", action="store_true", dest="opt")
    g = p.add_mutually_exclusive_group()
    for flag, stop in (("-E", "i"), ("-S", "s"), ("-c", "o")):
        g.add_argument(flag, action="store_const", const=stop, dest="stop")
    p.add_argument("-i", action="store_true", dest="separate", help="separate I and D")
    p.add_argument("-D", action="append", default=[], dest="defines")
    p.add_argument("-I", action="append", default=[], dest="includes")
    p.add_argument("-o", dest="out")
    p.add_argument("-j", type=int, dest="jobs")
    p.add_argument("--c0", help="c0 to use instead of the seed one (its output must fit the seed c1)")
    p.add_argument("--stage1", action="store_true", help="cpp, c0, c1 and c2 of 2.11BSD")
    p.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "seed":
            print(Seed().directory())
        elif a.cmd == "toolchain":
            status, text = toolchain(os.path.abspath(a.outdir), a.jobs, None if a.no_cache else DEFAULT_CACHE)
            sys.stdout.write(text)
            return status
        elif a.cmd == "libc":
            lib = build_libc(jobs=a.jobs)
            print(lib.libc)
            print("libc: %d members, %d bytes" % (len(lib.members), os.path.getsize(lib.libc)), file=sys.stderr)
        elif a.cmd in TOOLS:
            path = build_tool(a.cmd, jobs=a.jobs)
            print(path)
            print("%s: text %d, data %d, bss %d bytes" % ((a.cmd,) + sizes(path)), file=sys.stderr)
        elif a.cmd == "cpp":
            path = build_cpp(jobs=a.jobs)
            print(path)
            print("cpp: text %d, data %d, bss %d bytes" % sizes(path), file=sys.stderr)
        elif a.cmd == "c0":
            path = build_c0(jobs=a.jobs)
            print(path)
            print("c0: text %d, data %d, bss %d bytes" % sizes(path), file=sys.stderr)
        elif a.cmd == "c1":
            path = build_c1(jobs=a.jobs)
            print(path)
            print("c1: text %d, data %d, bss %d bytes" % sizes(path), file=sys.stderr)
        elif a.cmd == "c2":
            path = build_c2(jobs=a.jobs)
            print(path)
            print("c2: text %d, data %d, bss %d bytes" % sizes(path), file=sys.stderr)
        else:
            tools = Toolset.stage1() if a.stage1 else Toolset.seed()
            if a.c0:
                tools = tools.replace(c0=os.path.abspath(a.c0))
            if a.out and a.stop and len(a.files) > 1:
                ap.error("-o with -E, -S or -c takes one file")
            os.makedirs(os.path.join(WORK, "tmp"), exist_ok=True)
            with tempfile.TemporaryDirectory(dir=os.path.join(WORK, "tmp")) as tmp:
                outdir = tmp if a.out or not a.stop else os.getcwd()
                objects = [f for f in a.files if f.endswith((".o", ".a"))] if not a.stop else []
                results = compile_many([f for f in a.files if f not in objects], outdir, tools, jobs=a.jobs, opt=a.opt,
                                       defines=a.defines, includes=a.includes, stop=a.stop or "o")
                for r in results:
                    sys.stderr.write(r.messages)
                if not a.stop:
                    made = iter(results)
                    ordered = [f if f in objects else next(made).path for f in a.files]
                    link(ordered, os.path.abspath(a.out or "a.out"), tools, separate=a.separate)
                elif a.out:
                    _write_atomic(os.path.abspath(a.out), _read(results[0].path))
    except env.Missing as e:
        print("skipped: %s" % e, file=sys.stderr)
        return env.SKIP
    except (ToolError, m8krun.BuildError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
