"""Test programs for `m8krun --abi bsd` while there is no BSD libc yet (plan M1.6): system call stubs generated from
usr/src/sys/sys/init_sysent.c as doc/syscall.md describes them, a start file and a few print functions.  The programs
are built by our own cpp, c0, c1, c2, as and ld against the headers of this tree; nothing of the MUTOS libc is linked."""
import fcntl
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import termios
import time

import tc

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bsd")
SYSENT = os.path.join(tc.env.ROOT, "usr", "src", "sys", "sys", "init_sysent.c")

# C names that differ from the routine of the kernel; None: no plain stub
RENAME = {"rexit": "_exit", "saccess": "access", "smount": "mount", "sbrk": "brk", "nonet": None, "fork": None,
          "vfork": None, "pipe": None, "sigaction": None}

HEAD = """%s_ module
$NONSEGMENTED
constant
	FP	:= r14
	SP	:= r15
	X	:= external
	A	:= array
	B	:= byte
	W	:= word
	WV	:= wval
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
"""


def sysent():
    """-> [(number, name, argument words)] of init_sysent.c, built without INET (ifnet: nosys, errnet: nonet)"""
    text = open(SYSENT).read()
    text = text[text.index("struct sysent sysent[]"):]
    text = re.sub(r"/\*.*?\*/", "", text[:text.index("};")], flags=re.S)
    out = []
    for m in re.finditer(r"(ifnet|errnet)\((\d+),\s*(\w+)\)|\b(\d+),\s*(\w+)", text):
        if m.group(1):
            narg, name = 0, "nosys" if m.group(1) == "ifnet" else "nonet"
        else:
            narg, name = int(m.group(4)), m.group(5)
        out.append((len(out), name, narg))
    return out


def function(name, lines):
    return "%sE\n%s:\n%s%s" % ("G\t%s\tPR\n" % name, name, "".join("\t%s\n" % l for l in lines),
                          "end %s\n" % name)


def stubs():
    """the assembler module of the system calls"""
    out = [HEAD % "sys", "".join("X\t%s\t%s\n" % x for x in (("csv", "PR"), ("cret", "PR"), ("_errno", "A[%2 B]"),
                                                        ("_regs", "A[%40 B]"), ("_regsp", "A[%2 B]"), ("_regsq", "A[%2 B]")))]
    done = set()
    for num, name, narg in sysent():
        name = RENAME.get(name, name)
        if name is None or name == "nosys" or name in done:
            continue
        done.add(name)
        c = "_" + name
        out.append(function(c, ["sc\t#%%%X" % num, "jp\tc,cerror", "ret"]))
    for num, name in ((97, "_socket"), (135, "_socketpair"), (8, "_nosys8")):
        out.append(function(name, ["sc\t#%%%X" % num, "jp\tc,cerror", "ret"]))
    # fork: the parent resumes two bytes further than the child (doc/syscall.md)
    out.append(function("_fork", ["sc\t#%2", "jr\tfkid", "jp\tc,cerror", "ret", "fkid:", "xor\tr2,r2", "ret"]))
    # vfork: the child runs on the stack of the parent, so the return address stays in a register
    out.append(function("_vfork", ["pop\tr1,@SP", "sc\t#%42", "jr\tvkid", "jr\tc,vfail", "jp\t@r1",
                                    "vkid:", "xor\tr2,r2", "jp\t@r1",
                                    "vfail:", "push\t@SP,r1", "jp\tcerror"]))
    out.append(function("_pipe", ["sc\t#%2A", "jp\tc,cerror", "ld\tr1,%2(SP)", "ld\t@r1,r2", "ld\t%2(r1),r3",
                                  "xor\tr2,r2", "ret"]))
    # sigaction: the trampoline is an extra first argument
    out.append(function("_sigaction", ["pop\tr1,@SP", "ld\tr2,#sigtramp", "push\t@SP,r2", "push\t@SP,r1", "sc\t#%1F",
                                       "pop\tr1,@SP", "ld\t@SP,r1", "jp\tc,cerror", "ret"]))
    # r1 holds the handler; r15 points to signal number, code and pointer to the context
    out.append(function("sigtramp", ["call\t@r1", "ld\tr2,SP", "inc\tr2,#%6", "push\t@SP,r2", "push\t@SP,r2",
                                     "sc\t#%67", "halt"]))
    out.append(function("cerror", ["ld\t_errno,r2", "ld\tr2,#%FFFF", "ld\tr3,#%FFFF", "ret"]))
    out.append(regchk())
    out.append("end sys_\n")
    return "".join(out).replace("E\nfkid:", "fkid:")


def regchk():
    """for args.c: patterns in r0..r13, a call that succeeds (sync) and one that fails (close(-1)), and the registers
    after each in regs[0..15] and regs[16..31]"""
    lines = ["call\tcsv", "ld\t_regsp,SP"]
    lines += ["ld\tr%d,#%%%X" % (i, 0x1000 + i) for i in range(14)]
    lines += ["sc\t#%24", "ldm\t_regs,r0,#%10", "push\t@SP,#%FFFF", "push\t@SP,#%0", "sc\t#%6",
              "ldm\t%20+_regs,r0,#%10", "inc\tSP,#%4", "ld\t_regsq,SP", "jp\tcret"]
    return function("_regchk", lines)


def crt0():
    """start file with the frame routines of our c1"""
    return (HEAD % "crt" + "X	_main	PR\nX	__exit	PR\n" +
            "X	_environ	W\n" +
            function("start", ["ld\tr2,@SP", "ld\tr3,SP", "inc\tr3,#%2", "ld\tr4,r2", "add\tr4,r4", "add\tr4,r3",
                               "inc\tr4,#%2", "ld\t_environ,r4", "push\t@SP,r4", "push\t@SP,r3", "push\t@SP,r2",
                               "call\t_main", "inc\tSP,#%6", "push\t@SP,r2", "call\t__exit", "halt"]) +
            function("csv", ["pop\tr1,@SP", "push\t@SP,FP", "ld\tFP,SP", "sub\tSP,#%C", "ldm\t@SP,r8,#6", "jp\t@r1"]) +
            function("cret", ["ld\tr1,FP", "sub\tr1,#%C", "ldm\tr8,@r1,#6", "ld\tSP,FP", "pop\tFP,@SP", "ret"]) +
            "end crt_\n")


class Builder:
    """builds test programs into one directory"""

    def __init__(self, directory):
        self.dir = str(directory)
        self.include = tc.include_tree()
        tools = tc.Toolset.stage1(include=self.include)
        start = self.compile_text("crt0.s", crt0(), tools)
        empty = os.path.join(self.dir, "libc.a")
        with open(empty, "wb") as f:
            f.write(tc.archive([]))
        self.tools = tools.replace(crt0=start, libc=empty)
        self.common = [self.compile_text("sys.s", stubs(), tools),
                       tc.compile(os.path.join(DATA, "util.c"), self.dir, tools, stop="o", defines=["z8001"]).path]

    def compile_text(self, name, text, tools):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(text)
        return tc.compile(path, self.dir, tools).path

    def program(self, name):
        """tests/data/bsd/NAME.c -> the path of the program, with separate instruction and data space"""
        obj = tc.compile(os.path.join(DATA, name + ".c"), self.dir, self.tools, opt=True, defines=["z8001"]).path
        return tc.link([obj] + self.common, os.path.join(self.dir, name), self.tools, separate=True).path

    def overlaid(self, name, base, overlays):
        """base object files of tests/data/bsd and one list for each overlay -> the path of the program"""
        def obj(n):
            return tc.compile(os.path.join(DATA, n + ".c"), self.dir, self.tools, opt=True, defines=["z8001"]).path

        switch = self.compile_text("ovsw.s", HEAD % "ovsw" + function("_ovsw", ["ld\tr0,%2(SP)", "sc\t#%FF", "ld\tr2,r0", "ret"]) +
                                   "end ovsw_\n", self.tools)
        items = [obj(n) for n in base] + [switch]
        for group in overlays:
            items += ["-Z"] + [obj(n) for n in group]
        return tc.link(items + ["-Y"] + self.common, os.path.join(self.dir, name), self.tools, separate=True).path


def m8krun():
    """the m8krun under test.  BSD8000_M8KRUN_BSD names another one (counter-checks with a broken build), which leaves
    the binary that builds the programs, and with it the tool cache, as it is."""
    return os.environ.get("BSD8000_M8KRUN_BSD") or tc.m8krun.program()


def run(program, cwd, args=(), options=(), mounts=None, timeout=60, **kw):
    """-> CompletedProcess of the program under m8krun --abi bsd, with `cwd` as /w.  The program is copied there and
    run under its name in the guest, so that argv[0] names it in the guest too."""
    shutil.copy(program, os.path.join(str(cwd), os.path.basename(program)))
    cmd = [m8krun(), "--abi", "bsd", "-m", "/w=%s" % cwd]
    for guest, host in sorted((mounts or {}).items()):
        cmd += ["-m", "%s=%s" % (guest, host)]
    cmd += list(options) + ["--", "/w/" + os.path.basename(program)] + list(args)
    kw.setdefault("stdin", subprocess.DEVNULL)
    data = kw.pop("input", None)
    if data is not None:
        kw["stdin"] = subprocess.PIPE
    # a session of its own: after a timeout the processes of the guest (children of m8krun) are ended too
    with subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                          **kw) as proc:
        try:
            out, _ = proc.communicate(data, timeout=timeout)
        except BaseException:
            os.killpg(proc.pid, signal.SIGKILL)
            raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, None)


def terminal(program, cwd, inputs, timeout=60, options=()):
    """run the program under m8krun on a pseudo terminal of 24 x 80, as its session; `inputs` [(marker, bytes)]: the
    bytes are typed when the marker has appeared in the output -> (status, output with plain newlines)"""
    shutil.copy(program, os.path.join(str(cwd), os.path.basename(program)))
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("4H", 24, 80, 0, 0))

    def session():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    cmd = [m8krun(), "--abi", "bsd", "-m", "/w=%s" % cwd] + list(options) + \
        ["--", "/w/" + os.path.basename(program)]
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdin=slave, stdout=slave, stderr=slave, preexec_fn=session)
    os.close(slave)
    out, pending, end = b"", list(inputs), time.monotonic() + timeout
    try:
        while time.monotonic() < end:
            if pending and pending[0][0] in out.replace(b"\r\n", b"\n"):
                marker, typed = pending.pop(0)
                time.sleep(0.2)             # until the program reads
                os.write(master, typed)
            if not select.select([master], [], [], 0.05)[0]:
                if proc.poll() is not None:
                    break
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
        try:
            status = proc.wait(max(1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            status = None
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        os.close(master)
    return status, out.replace(b"\r\n", b"\n")


def expected(name):
    with open(os.path.join(DATA, name + ".out"), "rb") as f:
        return f.read()
