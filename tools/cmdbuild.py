"""Build the commands of 2.11BSD PL500 for the Z8001 (plan M4.5, doc/commands.md) with the stage 2 tool chain of
tools/tc.py, as the make files of PL500 build them, install them into a tree and put the tree into a root file system.

  python3 -I tools/cmdbuild.py [-o DIR] [-j N] [--no-cache] [--image FILE [--blocks N]] [NAME...]

DIR (default work/commands) gets bin/NAME (the linked programs), root/ (the installed tree) and sizes.txt.
Exit status 0; 1 for an error of a pass; 77 when the emulator project or the seed disk is missing.
"""
import argparse
import concurrent.futures
import dataclasses
import os
import re
import shlex
import shutil
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aout     # noqa: E402
import env      # noqa: E402
import fs211    # noqa: E402
import tc       # noqa: E402

SRC = tc.SRC
ETC = os.path.join(SRC, "etc")
# headers that are not named *.h: tc.compile takes only those
RENAMED = {"yacc": ["dextern", "files"], "make": ["defs"]}
# libraries of usr/src/usr.lib: name -> (directory, sources), flags from its Makefile
LIBRARIES = {"termcap": ("usr.lib/libtermlib", ("termcap.c", "tgoto.c", "tputs.c"))}
# the groups of usr/src/etc/group
GID = {"wheel": 0, "daemon": 1, "kmem": 2, "sys": 3, "tty": 4, "operator": 5, "staff": 10, "bin": 20}


@dataclasses.dataclass(frozen=True)
class Program:
    name: str
    dir: str                    # below usr/src
    sources: tuple
    path: str                   # where "make install" of PL500 puts it
    make: str = None            # directory of the Makefile that holds CFLAGS and LDFLAGS (default: dir)
    mode: int = 0o755
    group: str = "staff"
    links: tuple = ()           # further names (hard links)
    libs: tuple = ()            # of LIBRARIES
    strings: bool = False       # the Makefile runs the sources through xstr
    ldflags: tuple = ()         # loader options that the Makefile writes into the command line, not into LDFLAGS


def _one(name, directory, path=None, **kw):
    """a program of one source file NAME.c in bin, usr.bin or ucb"""
    return Program(name, directory, (name + ".c",), path or "/%s/%s" % (directory.replace(".", "/"), name), **kw)


def _own(name, directory, path, sources=None, **kw):
    """a program with a directory and Makefile of its own"""
    return Program(name, directory, tuple(sources or (name + ".c",)), path, **kw)


PROGRAMS = {p.name: p for p in [
    _one("cat", "bin"), _one("chgrp", "bin"), _one("chmod", "bin"), _one("cmp", "bin"), _one("cp", "bin"),
    _one("date", "bin"), _one("dd", "bin"), _one("df", "bin", mode=0o2755, group="operator"), _one("du", "bin"),
    _one("echo", "bin"), _one("ed", "bin", links=("/bin/e",)), Program("expr", "bin", ("expr.y",), "/bin/expr"),
    _one("grep", "bin"), _one("kill", "bin"), _one("ln", "bin"), _one("mv", "bin"),
    _one("od", "bin"), _one("pwd", "bin"), _one("rm", "bin"), _one("rmdir", "bin"), _one("sync", "bin"),
    _one("tee", "bin"), _one("who", "bin"),
    _own("ls", "bin/ls", "/bin/ls", ("ls.c", "stat_flags.c")),
    _own("sh", "bin/sh", "/bin/sh", sorted(n for n in os.listdir(os.path.join(SRC, "bin/sh")) if n.endswith(".c"))),
    _own("mkdir", "bin/mkdir", "/bin/mkdir"), _own("touch", "usr.bin/touch", "/usr/bin/touch"),
    _own("sed", "bin/sed", "/bin/sed", ("sed0.c", "sed1.c")),
    _own("test", "bin/test", "/bin/test", ("test.c", "operators.c"), links=("/bin/[",)),
    _own("stty", "bin/stty", "/bin/stty"),
    _own("ps", "bin/ps", "/bin/ps", mode=0o2755, group="kmem", ldflags=("-i",)),
    _own("diff", "bin/diff", "/bin/diff", ("diff.c", "diffdir.c", "diffreg.c")),
    _own("diffh", "bin/diff", "/usr/libexec/diffh", ("diffh.c",)),
    _own("make", "bin/make", "/bin/make", ("ident.c", "main.c", "doname.c", "misc.c", "files.c", "dosys.c", "gram.y"),
         group="wheel", strings=True),
    _one("basename", "usr.bin"), _one("sleep", "usr.bin"), _one("sort", "usr.bin"), _one("tr", "usr.bin"), _one("tty", "usr.bin"), _one("uniq", "usr.bin"),
    Program("egrep", "usr.bin", ("egrep.y",), "/usr/bin/egrep"),
    _own("find", "usr.bin/find", "/usr/bin/find", group="wheel"),
    _own("id", "usr.bin/id", "/usr/bin/id"),
    _one("head", "ucb", "/usr/ucb/head", group="wheel"), _one("tail", "ucb", "/usr/ucb/tail", group="wheel"),
    _one("wc", "ucb", "/usr/ucb/wc", group="wheel"),
    _own("more", "ucb/more", "/usr/ucb/more", links=("/usr/ucb/page",), libs=("termcap",)),
    _own("init", "sbin/init", "/etc/init", mode=0o700),
    _own("mount", "sbin/mount", "/sbin/mount", ("mount.c", "getmntopts.c", "mount_ufs.c")),
    _own("umount", "sbin/umount", "/sbin/umount"),
    _own("mkfs", "sbin/mkfs", "/sbin/mkfs"),
    _own("mknod", "sbin/mknod", "/sbin/mknod"),
    _own("fsck", "sbin/fsck", "/sbin/fsck", ("dir.c", "inode.c", "main.c", "pass1.c", "pass1b.c", "pass2.c",
                                             "pass3.c", "pass4.c", "pass5.c", "setup.c", "utilities.c"),
         group="wheel", strings=True),
    _own("reboot", "sbin/reboot", "/sbin/reboot", links=("/sbin/halt", "/sbin/fastboot")),
    _own("chown", "usr.sbin/chown", "/usr/sbin/chown"),
    _own("update", "usr.sbin/update", "/usr/sbin/update"),
]}

# shell scripts that the Makefiles install: path -> (source below usr/src, group)
SCRIPTS = {"/bin/false": ("bin/false.sh", "wheel"), "/bin/true": ("bin/true.sh", "wheel"),
           "/usr/bin/groups": ("usr.bin/id/groups.sh", "staff"), "/usr/bin/whoami": ("usr.bin/id/whoami.sh", "staff")}
# further files of the tree: path -> source below usr/src
DATA = {"/usr/share/misc/more.help": "ucb/more/more.help"}

# ---- device nodes: ONE table, majors of usr/src/sys/z8001/conf.c, names and modes of usr/src/etc/MAKEDEV
MD_BLOCK, MD_RAW, FD_CHAR = 5, 14, 26
DEVICES = [  # name, kind, major, minor, mode, group
    ("console", "c", 0, 0, 0o622, "tty"), ("mem", "c", 1, 0, 0o640, "kmem"), ("kmem", "c", 1, 1, 0o640, "kmem"),
    ("null", "c", 1, 2, 0o666, "wheel"), ("zero", "c", 1, 3, 0o444, "wheel"), ("tty", "c", 9, 0, 0o666, "wheel"),
    ("klog", "c", 22, 0, 0o600, "wheel"), ("errlog", "c", 22, 1, 0o600, "wheel"),
    ("stdin", "c", FD_CHAR, 0, 0o666, "wheel"), ("stdout", "c", FD_CHAR, 1, 0o666, "wheel"),
    ("stderr", "c", FD_CHAR, 2, 0o666, "wheel"),
] + [("%s%d%s" % (prefix, unit, part), kind, major, unit * 8 + k, 0o640, "operator")     # assumed names
     for unit in (0, 4) for k, part in enumerate("abcdefgh")       # unit 4: the GIDE drive of the root
     for prefix, kind, major in (("md", "b", MD_BLOCK), ("rmd", "c", MD_RAW))]

RC = """#
# /etc/rc of BSD 8000 for single user work (plan M4.5); the file of 2.11BSD needs sysctl, the network and daemons
#
HOME=/; export HOME
PATH=/bin:/sbin:/usr/sbin:/usr/ucb:/usr/bin:/etc; export PATH
umount -a
mount -a
(cd /tmp; rm -rf ./*)
update
date
exit 0
"""
PROFILE = "PATH=/bin:/sbin:/usr/sbin:/usr/ucb:/usr/bin:/etc\nexport PATH\n"
# name -> (contents, mode); None: the file of usr/src/etc
ETC_FILES = {
    "rc": (RC, 0o644),
    # init of 2.11BSD runs /etc/autoconfig first and takes a failure for a configuration error; there is nothing to
    # configure here
    "autoconfig": ("#!/bin/sh\nexit 0\n", 0o755),
    "fstab": ("/dev/md4a\t/\tufs\trw\t1\t1\n", 0o644),
    "master.passwd": (None, 0o600),
    "group": (None, 0o644),
    "shells": (None, 0o644),
    "ttys": ('console\t"/usr/libexec/getty std.9600"\tvt100\toff secure\n', 0o644),
}


def passwd_of(master):
    """/etc/passwd as mkpasswd writes it from master.passwd: no password, class, change and expire fields"""
    out = []
    for line in master.splitlines():
        f = line.split(":")
        if len(f) == 10:
            out.append(":".join([f[0], "*", f[2], f[3], f[7], f[8], f[9]]))
    return "".join(x + "\n" for x in out)


DIRECTORIES = [("/bin", 0o755), ("/dev", 0o755), ("/etc", 0o755), ("/mnt", 0o755), ("/sbin", 0o755),
               ("/tmp", 0o1777), ("/usr", 0o755), ("/usr/adm", 0o755), ("/usr/bin", 0o755),
               ("/usr/libexec", 0o755), ("/root", 0o755), ("/usr/sbin", 0o755), ("/usr/share", 0o755), ("/usr/share/misc", 0o755),
               ("/usr/tmp", 0o1777), ("/usr/ucb", 0o755), ("/var", 0o755), ("/var/run", 0o755)]


def makefile_flags(path):
    """(CFLAGS, LDFLAGS) of a Makefile as word lists, ${NAME} expanded"""
    with open(path, encoding="latin-1") as f:
        text = f.read().replace("\\\n", " ")
    values = dict(re.findall(r"(?m)^([A-Za-z0-9_]+)[ \t]*=[ \t]*(.*?)[ \t]*$", text))

    def expand(v):
        return re.sub(r"\$[{(](\w+)[})]", lambda m: expand(values.get(m.group(1), "")), v)

    return tuple(shlex.split(expand(values.get(n, ""))) for n in ("CFLAGS", "LDFLAGS"))


def compile_options(flags, origin):
    """CFLAGS of a Makefile -> keywords of tc.compile; `origin` is the source directory -I is relative to"""
    out = {"opt": False, "defines": ["z8001"], "includes": [], "c0_options": []}
    for f in flags:
        if f == "-O":
            out["opt"] = True
        elif f == "-w":
            out["c0_options"].append("-w")
        elif f.startswith("-D"):
            out["defines"].append(f[2:])
        elif f.startswith("-I"):
            d = os.path.normpath(os.path.join(origin, f[2:]))
            if d != os.path.normpath(origin):
                out["includes"].append(d)
        else:
            raise tc.ToolError("driver", None, "unknown compiler option %s" % f, origin)
    return out


class Builder:
    """builds programs of PROGRAMS into `directory` with `tools` (default: stage 2)"""

    def __init__(self, directory=None, tools=None, jobs=None, cache=tc.DEFAULT_CACHE, edits=None):
        """`edits` {program: {source file: [(old, new)]}}: changes of the copies that are compiled (counter-checks)"""
        self.dir = os.path.abspath(str(directory or os.path.join(tc.WORK, "commands")))
        self.jobs = jobs or 3
        self.tools = tools or tc.Toolset.stage2(jobs=self.jobs, cache=cache)
        self.cache = cache
        self.edits = edits or {}
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin, exist_ok=True)
        self.lock = threading.RLock()
        self.done = {}

    # ---- sources

    def sources(self, name, directory, files):
        """copy `files` and the headers of `directory` -> {source: path of the copy}; headers without .h get one"""
        out = os.path.join(self.dir, "src-" + name)
        origin = os.path.join(SRC, directory)
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        renamed = RENAMED.get(name, [])
        for n in sorted(os.listdir(origin)):
            path = os.path.join(origin, n)
            if os.path.isfile(path) and (n in files or n in renamed or n.endswith((".h", "par"))):
                target = os.path.join(out, n + ".h" if n in renamed else n)
                shutil.copy(path, target)
        for target in os.listdir(out):
            path = os.path.join(out, target)
            with open(path, encoding="latin-1", newline="") as f:
                text = f.read()
            new = text
            for header in renamed:
                new = re.sub(r'#(\s*)include(\s*)"%s"' % header, r'#\1include\2"%s.h"' % header, new)
            for old, changed in self.edits.get(name, {}).get(target, []):
                if new.count(old) != 1:
                    raise tc.ToolError("edit", None, "%s: %r found %d times" % (target, old, new.count(old)), name)
                new = new.replace(old, changed)
            if new != text:
                with open(path, "w", encoding="latin-1", newline="") as f:
                    f.write(new)
        return {f: os.path.join(out, f) for f in files}

    # ---- the programs that the build itself runs

    def tool(self, name, directory, files, makefile):
        """yacc and xstr: a program of the guest that the make files use -> its path"""
        with self.lock:
            if name not in self.done:
                cflags, ldflags = makefile_flags(os.path.join(SRC, makefile, "Makefile"))
                options = compile_options(cflags, os.path.join(SRC, directory))
                objects = [self.compile(name, p, options) for p in self.sources(name, directory, files).values()]
                self.done[name] = self.link(name, objects, ldflags)
            return self.done[name]

    def run(self, program, cwd, args, mounts=None):
        status, out = tc.run_guest(program, args, cwd, mounts=mounts, abi="bsd")
        if status != 0:
            raise tc.ToolError(os.path.basename(program), status, out, cwd)
        return out

    def yacc(self, path):
        """run yacc on `path` -> the path of the C source NAME_y.c beside it"""
        yacc = self.tool("yacc", "usr.bin/yacc", ("y1.c", "y2.c", "y3.c", "y4.c"), "usr.bin/yacc")
        work = os.path.dirname(path)
        table = os.path.join(work, "y.tab.c")
        if os.path.exists(table):
            os.unlink(table)
        out = self.run(yacc, work, [os.path.basename(path)],
                       mounts={"/usr/share/misc": os.path.join(SRC, "usr.bin", "yacc")})
        if not os.path.exists(table):
            raise tc.ToolError("yacc", 0, out, path)
        result = path[:-2] + "_y.c"
        os.rename(table, result)
        return result

    # ---- compile and link

    def compile(self, name, path, options):
        return tc.compile(path, os.path.join(self.dir, "obj-" + name), self.tools, cache=self.cache, **options).path

    def strings_objects(self, name, paths, options):
        """the .c.o rule of the Makefiles that use xstr: cc -E | xstr -c -; cc -c x.c; then xstr; cc -c xs.c"""
        xstr = self.tool("xstr", "ucb", ("xstr.c",), "ucb")
        work = os.path.dirname(paths[0])
        for f in ("strings", "x.c", "xs.c"):
            if os.path.exists(os.path.join(work, f)):
                os.unlink(os.path.join(work, f))
        objects = []
        for path in paths:
            stem = os.path.splitext(os.path.basename(path))[0]
            i = tc.compile(path, os.path.join(self.dir, "cpp-" + name), self.tools, cache=self.cache, stop="i",
                           defines=options["defines"], includes=options["includes"]).path
            shutil.copy(i, os.path.join(work, "xstr.in"))
            self.run(xstr, work, ["-c", "xstr.in"])
            # cc -c x.c of the original names every object x.o and renames it; here x.c gets the name of the source
            os.replace(os.path.join(work, "x.c"), os.path.join(work, "x_%s.c" % stem))
            objects.append(self.compile(name, os.path.join(work, "x_%s.c" % stem), options))
        self.run(xstr, work, [])
        # the Makefiles compile the strings without CFLAGS: "cc -c xs.c" (c2 could not hold the table)
        objects.append(self.compile(name, os.path.join(work, "xs.c"), dict(options, opt=False)))
        return objects

    def link(self, name, objects, ldflags, out=None):
        unknown = [f for f in ldflags if f != "-i"]
        if unknown:
            raise tc.ToolError("driver", None, "unknown loader option %s" % unknown, name)
        return tc.link(objects, out or os.path.join(self.bin, name), self.tools, separate="-i" in ldflags,
                       cache=self.cache).path

    def library(self, name):
        with self.lock:
            key = "lib" + name
            if key not in self.done:
                directory, files = LIBRARIES[name]
                cflags, _ = makefile_flags(os.path.join(SRC, directory, "Makefile"))
                options = compile_options(cflags, os.path.join(SRC, directory))
                members = []
                for path in self.sources(key, directory, files).values():
                    obj = self.compile(key, path, options)
                    with open(obj, "rb") as f:
                        members.append(aout.Member(os.path.basename(obj), f.read()))
                lib = os.path.join(self.dir, key + ".a")
                tc._write_atomic(lib, aout.write_archive(members, ranlib=True))
                self.done[key] = lib
            return self.done[key]

    def build(self, name):
        """-> the path of the program bin/NAME (linked with symbols, as "cc" leaves it)"""
        with self.lock:
            if name in self.done:
                return self.done[name]
        p = PROGRAMS[name]
        cflags, ldflags = makefile_flags(os.path.join(SRC, p.make or p.dir, "Makefile"))
        options = compile_options(cflags, os.path.join(SRC, p.dir))
        paths = []
        for f, source in self.sources(name, p.dir, p.sources).items():
            paths.append(self.yacc(source) if f.endswith(".y") else source)
        if p.strings:
            objects = self.strings_objects(name, paths, options)
        else:
            objects = [self.compile(name, source, options) for source in paths]
        objects += [self.library(n) for n in p.libs]
        out = self.link(name, objects, list(ldflags) + list(p.ldflags))
        with self.lock:
            self.done[name] = out
        return out

    def build_all(self, names=None):
        """-> {name: path}, `jobs` programs at a time"""
        names = list(names or PROGRAMS)
        with concurrent.futures.ThreadPoolExecutor(self.jobs) as pool:
            return dict(zip(names, pool.map(self.build, names)))

    # ---- the installed tree

    def install(self, names=None, root=None):
        """build and install -> {path in the guest: (kind, value, mode, gid)} and the tree below `root`.
        kind: "d" directory, "f" file (value: host path), "l" hard link (value: guest path), "b"/"c" device
        (value: (major, minor)).  Device nodes are in the table only: the host tree has none."""
        root = root or os.path.join(self.dir, "root")
        built = self.build_all(names)
        entries = {d: ("d", None, mode, 0) for d, mode in DIRECTORIES}
        for name, program in built.items():
            p = PROGRAMS[name]
            target = os.path.join(self.dir, "stripped", name)
            # "install -s": the programs are installed without their symbol table
            tc._write_atomic(target, strip(program), 0o755)
            entries[p.path] = ("f", target, p.mode, GID[p.group])
            for link in p.links:
                entries[link] = ("l", p.path, p.mode, GID[p.group])
        for path, (source, group) in SCRIPTS.items():
            entries[path] = ("f", os.path.join(SRC, source), 0o755, GID[group])
        for path, source in DATA.items():
            entries[path] = ("f", os.path.join(SRC, source), 0o444, 0)
        etc = os.path.join(self.dir, "etc")
        for name, (text, mode) in ETC_FILES.items():
            if text is None:
                source = os.path.join(ETC, name)
            else:
                source = os.path.join(etc, name)
                tc._write_atomic(source, text.encode("ascii"), 0o644)
            entries["/etc/" + name] = ("f", source, mode, 0)
        with open(os.path.join(ETC, "master.passwd"), encoding="ascii") as f:
            tc._write_atomic(os.path.join(etc, "passwd"), passwd_of(f.read()).encode("ascii"))
        entries["/etc/passwd"] = ("f", os.path.join(etc, "passwd"), 0o644, 0)
        tc._write_atomic(os.path.join(etc, "empty"), b"")
        for path in ("/var/run/utmp", "/usr/adm/wtmp"):
            entries[path] = ("f", os.path.join(etc, "empty"), 0o644, 0)
        tc._write_atomic(os.path.join(etc, "profile"), PROFILE.encode("ascii"))
        entries["/root/.profile"] = ("f", os.path.join(etc, "profile"), 0o644, 0)
        entries["/.profile"] = ("l", "/root/.profile", 0o644, 0)
        # the messages of strerror(), which the stage 2 tool chain writes beside its programs with its mkerrlst
        messages = os.path.join(os.path.dirname(self.tools.cpp), "syserrlst")
        if not os.path.isfile(messages):
            raise tc.ToolError("driver", None, "no syserrlst beside the tools", messages)
        entries["/etc/syserrlst"] = ("f", messages, 0o444, 0)
        for name, kind, major, minor, mode, group in DEVICES:
            entries["/dev/" + name] = (kind, (major, minor), mode, GID[group])
        _tree(root, entries)
        return entries

    def image(self, path, names=None, blocks=8192):
        """build, install and write a root file system of `blocks` blocks of 1 KB into `path` -> the entries"""
        entries = self.install(names)
        fs = fs211.FileSystem.mkfs(path, blocks)
        try:
            populate(fs, entries)
        finally:
            fs.close()
        return entries


def strip(program):
    """the file without symbols and relocation, as "install -s" leaves it"""
    with open(program, "rb") as f:
        data = f.read()
    o = aout.read(data)
    o.symbols = []
    return aout.write(o)


def _tree(root, entries):
    """the files, directories and hard links of `entries` below the host directory `root`"""
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    order = {"d": 0, "f": 1, "l": 2}
    for path, (kind, value, mode, _) in sorted(entries.items(), key=lambda e: (order.get(e[1][0], 3), e[0])):
        host = root + path
        if kind in ("b", "c"):
            continue
        os.makedirs(os.path.dirname(host), exist_ok=True)
        if kind == "d":
            os.makedirs(host, exist_ok=True)
        elif kind == "l":
            os.link(root + value, host)
            continue
        else:
            shutil.copyfile(value, host)
        # the owner of the tree keeps read and write access, or the next run could not replace it
        os.chmod(host, mode | (0o700 if kind == "d" else 0o400))


def populate(fs, entries):
    """put `entries` of Builder.install() into an open file system of tools/fs211.py, owner root"""
    order = {"d": 0, "f": 1, "b": 1, "c": 1, "l": 2}
    for path, (kind, value, mode, gid) in sorted(entries.items(), key=lambda e: (order[e[1][0]], e[0])):
        if kind == "d":
            if fs.exists(path):
                fs.chmod(path, mode)
                fs.chown(path, 0, gid)
            else:
                fs.mkdir(path, mode, 0, gid)
        elif kind == "f":
            with open(value, "rb") as f:
                fs.create(path, f.read(), mode, 0, gid)
        elif kind == "l":
            fs.link(value, path)
        else:
            fs.mknod(path, kind, value[0], value[1], mode, 0, gid)


def size_table(built):
    """[(name, text, data, bss, overlays, separate I and D)]"""
    out = []
    for name, path in sorted(built.items()):
        with open(path, "rb") as f:
            magic = f.read(2)
        text, data, bss = tc.sizes(path)
        out.append((name, text, data, bss, magic in (b"\xe8\x30", b"\xe8\x31"), magic in (b"\xe8\x11", b"\xe8\x31")))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="cmdbuild.py", description=__doc__.split("\n\n")[0])
    p.add_argument("-o", dest="outdir")
    p.add_argument("-j", dest="jobs", type=int, default=3)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--image", help="also write a root file system image")
    p.add_argument("--blocks", type=int, default=8192)
    p.add_argument("names", nargs="*", metavar="NAME")
    a = p.parse_args(argv)
    unknown = set(a.names) - set(PROGRAMS)
    if unknown:
        p.error("no such program: " + " ".join(sorted(unknown)))
    try:
        builder = Builder(a.outdir, jobs=a.jobs, cache=None if a.no_cache else tc.DEFAULT_CACHE)
        names = a.names or None
        if a.image:
            builder.image(a.image, names, a.blocks)
        else:
            builder.install(names)
        rows = size_table(builder.build_all(names))
    except env.Missing as e:
        print("cmdbuild: %s" % e, file=sys.stderr)
        return 77
    except (tc.ToolError, fs211.FsError) as e:
        print("cmdbuild: %s" % e, file=sys.stderr)
        return 1
    lines = ["%-10s %6s %6s %6s %s" % ("program", "text", "data", "bss", "overlays / separate I and D")]
    lines += ["%-10s %6d %6d %6d %s / %s" % (n, t, d, b, "yes" if o else "no", "yes" if s else "no")
              for n, t, d, b, o, s in rows]
    table = "\n".join(lines) + "\n"
    with open(os.path.join(builder.dir, "sizes.txt"), "w") as f:
        f.write(table)
    print(table, end="")
    print("installed %d programs in %s" % (len(rows), os.path.join(builder.dir, "root")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
