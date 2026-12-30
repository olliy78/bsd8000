"""Compile probe of the 2.11BSD kernel for the Z8001 (plan M0.6, M0.7): every C file of sys/sys and sys/pdp in the
GENERIC configuration, compiled with stage 1 and assembled; nothing is linked or run.

  python3 -I tools/kprobe.py [-O] [-j N] [FILE...]      table of sizes, messages; exit status 1 if a file fails
  python3 -I tools/kprobe.py --data 2,4,6               estimate of the kernel data space for so many users

The files of sys/sys see the machine headers of the Z8001 (a temporary copy of usr/src/sys in which the link
`machine` points to z8001, as conf/config makes it), those of sys/pdp the headers they were written for.

The cpp of 2.11BSD does the preprocessing (stage 1, headers of this tree only), as cc would call it."""
import argparse
import atexit
import concurrent.futures
import glob
import os
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ircode   # noqa: E402
import tc       # noqa: E402

SYS = os.path.join(tc.env.ROOT, "usr", "src", "sys")
CONFIG = os.path.join(SYS, "GENERIC")
WORK = os.path.join(tc.WORK, "kprobe")
DEFINES = ("KERNEL", "GENERIC", "unix", "z8001")
# only for the network, which is not in the first release
NETWORK = {"sys/" + n for n in ("sys_net.c", "sys_socket.c", "uipc_domain.c", "uipc_mbuf.c", "uipc_proto.c", "uipc_socket.c",
                                "uipc_socket2.c", "uipc_syscalls.c", "uipc_usrreq.c")} | {"pdp/in_cksum.c"}
# programs for the build machine or the user, not kernel modules
PROGRAMS = {"pdp/genassym.c"}


def sources():
    """-> file names relative to sys, without network and programs"""
    names = [os.path.relpath(f, SYS) for d in ("sys", "pdp") for f in sorted(glob.glob(os.path.join(SYS, d, "*.c")))]
    return [n for n in names if n not in NETWORK | PROGRAMS]


def toolset():
    """stage 1 with the headers of this tree"""
    return tc.Toolset.stage1(include=tc.include_tree())


_staged, _staging = [], threading.Lock()


def z8001_tree():
    """-> the copy of usr/src/sys with machine -> z8001; one for each process, as test files run in parallel"""
    with _staging:
        if not _staged:
            os.makedirs(WORK, exist_ok=True)
            scratch = tempfile.mkdtemp(prefix="z8001-", dir=WORK)
            atexit.register(shutil.rmtree, scratch, True)
            top = os.path.join(scratch, "sys")
            shutil.copytree(SYS, top, symlinks=True)
            link = os.path.join(top, "machine")
            os.unlink(link)
            os.symlink("z8001", link)
            _staged.append(top)
    return _staged[0]


def place(name):
    """-> (the copy of sys that the file `name` sees, its configuration directory)"""
    top = z8001_tree() if name.startswith("sys/") else SYS
    return top, os.path.join(top, os.path.basename(CONFIG))


INCLUDES = [".", "../h", ".."]           # "..": <machine/x.h>


def preprocess(name, out, tools, defines=DEFINES):
    """`name` relative to sys, or an absolute path (a text that includes headers as a file of GENERIC would)"""
    if os.path.isabs(name):
        root = os.path.dirname(name)
        return tc.preprocess_tree(os.path.basename(name), out, tools, root, root, ["/s/GENERIC", "/s/h"], defines,
                                  mounts={"/s": SYS})[0]
    top, config = place(name)
    return tc.preprocess_tree(os.path.join("..", name), out, tools, config, top, INCLUDES, defines)[0]


def object_sizes(path):
    head = tc._read(path)[:8]
    return tuple(int.from_bytes(head[i:i + 2], "big") for i in (2, 4, 6))


def one(name, tools, opt=False):
    """-> dict(text, data, bss, common {name: size}, messages)"""
    out = os.path.join(WORK, os.path.dirname(name))
    stem = os.path.splitext(os.path.basename(name))[0]
    i = preprocess(name, os.path.join(out, stem + ".i"), tools)
    t1 = tc.compile(i, out, tools, stop="c0")
    common = {}
    for r in ircode.decode(tc._read(t1.path)):
        if r[0] == "CSPACE":
            common[r[1]] = max(common.get(r[1], 0), r[2])
    o = tc.compile(i, out, tools, opt=opt)
    text, data, bss = object_sizes(o.path)
    return dict(text=text, data=data, bss=bss, common=common, messages=t1.messages, t1=t1.path)


def run(names=None, opt=False, jobs=None, tools=None):
    """-> ({name: result}, {name: ToolError})"""
    tools = tools or toolset()
    names = names or sources()
    good, bad = {}, {}

    def guarded(name):
        try:
            return name, one(name, tools, opt), None
        except (tc.ToolError, ircode.FormatError) as e:
            return name, None, e

    with concurrent.futures.ThreadPoolExecutor(jobs or tc.default_jobs()) as pool:
        for name, result, error in pool.map(guarded, names):
            if error:
                bad[name] = error
            else:
                good[name] = result
    return good, bad


# What the compiler cannot tell, in bytes.  ASSUMED until M2.2 (memory map) and M3 (drivers) replace it.
ALLOWANCE = (("drivers: floppy, hard disk, console, clock", 3072), ("data of the assembler parts", 1024),
             ("fixed objects shared with the U880", 1536), ("u area and kernel stack, one page", 4096),
             ("window in place of segment 5, two pages", 8192), ("second window for copies, one page", 4096))
STRUCTS = ("proc", "inode", "file", "text", "buf", "mount", "callout", "cblock", "mapent", "user", "tty", "label_t")


def compile_text(name, text, tools, defines=DEFINES):
    """compile C text as if it were a file of the configuration directory -> (object sizes, common, object path)"""
    out = os.path.join(WORK, "param")
    os.makedirs(out, exist_ok=True)
    c = os.path.join(out, name + ".c")
    with open(c, "w") as f:
        f.write(text)
    i = preprocess(c, os.path.join(out, name + ".i"), tools, defines)
    common = {}
    for r in ircode.decode(tc._read(tc.compile(i, out, tools, stop="c0").path)):
        if r[0] == "CSPACE":
            common[r[1]] = max(common.get(r[1], 0), r[2])
    o = tc.compile(i, out, tools).path
    return object_sizes(o), common, o


def struct_sizes(tools=None):
    """-> {name: bytes} as the compiler lays the structures out"""
    text = "".join('#include "../h/%s.h"\n' % h for h in ("param", "systm", "buf", "time", "resource", "proc", "text", "file", "dir",
                                                          "inode", "fs", "mount", "callout", "map", "clist", "ioctl", "tty", "user"))
    text += "int sizes[] = {%s};\n" % ", ".join("sizeof(struct %s)" % n for n in STRUCTS)
    (_, data, _), _, path = compile_text("sizes", text, tools or toolset())
    raw = tc._read(path)
    at = 16 + object_sizes(path)[0]
    return {n: int.from_bytes(raw[at + 2 * k:at + 2 * k + 2], "big") for k, n in enumerate(STRUCTS)}


def param_text(users, nbuf=32):
    text = tc._read(os.path.join(SYS, "conf", "param.c")).decode("latin-1")
    for key, value in (("MAXUSERS", users), ("NBUF", nbuf), ("LINEHZ", 50), ("TIMEZONE", 0), ("DST", 0)):
        text = text.replace("%%%s%%" % key, str(value))
    return text


def data_estimate(users, good, tools=None, nbuf=32, clists_outside=True):
    """-> [(what, bytes)]: the modules' own data, the tables of param.c for USERS, the allowances"""
    tools = tools or toolset()
    defines = DEFINES + (("UCB_CLIST",) if clists_outside else ())
    (_, data, bss), tables, _ = compile_text("param%d" % users, param_text(users, nbuf), tools, defines)
    common = {}
    for r in good.values():
        for n, size in r["common"].items():
            common[n] = max(common.get(n, 0), size)
    own = sum(size for n, size in common.items() if n not in tables)
    return [("initialized data of the modules", sum(r["data"] for r in good.values())), ("static BSS of the modules", sum(r["bss"] for r in good.values())),
            ("common variables outside param.c", own), ("param.c: data", data + bss), ("param.c: tables", sum(tables.values()))] + list(ALLOWANCE)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-O", action="store_true", dest="opt")
    ap.add_argument("-j", type=int, dest="jobs")
    ap.add_argument("--data", metavar="USERS", help="comma separated list")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    good, bad = run(a.files, a.opt, a.jobs)
    if a.data:
        columns = [data_estimate(int(n), good) for n in a.data.split(",")]
        print("%-44s" % "users" + "".join("%7s" % n for n in a.data.split(",")))
        for row in zip(*columns):
            print("%-44s" % row[0][0] + "".join("%7d" % r[1] for r in row))
        sums = [sum(b for _, b in c) for c in columns]
        print("%-44s" % "sum" + "".join("%7d" % n for n in sums))
        print("%-44s" % "to spare of 64 KB" + "".join("%7d" % (65536 - n) for n in sums))
        print("structures: " + ", ".join("%s %d" % kv for kv in struct_sizes().items()))
        return 1 if bad else 0
    for n, r in good.items():
        print("%-24s %6d %5d %5d" % (n, r["text"], r["data"], r["bss"]))
    print("%-24s %6d %5d %5d   (%d files)" % (("sum",) + tuple(sum(r[k] for r in good.values()) for k in ("text", "data", "bss"))
                                              + (len(good),)))
    common = {}
    for r in good.values():
        for n, size in r["common"].items():
            common[n] = max(common.get(n, 0), size)
    print("common: %d names, %d bytes" % (len(common), sum(common.values())))
    for n, e in bad.items():
        print("FAILED %s: %s" % (n, str(e)[:700]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
