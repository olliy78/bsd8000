"""The programs of tests/data/bsd (written for m8krun, plan M1.5) on the kernel with the memory disk (plan M3.4):
each must end with 0 and print what it prints under m8krun.  The differences that are left are listed in
DIFFERENT, each with its reason."""
import os
import shutil

import pytest

import bsdutil
import kmem
import tc
from bsdprog import OVERLAYS
from kmemfix import DATA, Built

pytestmark = pytest.mark.system

NAMES = ["args", "proc", "vfork", "exec", "sig", "intr", "sigret", "pgrp", "time", "ids", "ovm",
         "pipe", "dir", "file", "link", "stat", "misc"]
# name -> [(line under m8krun, line under the kernel)]: the kernel does what PL500 does, m8krun something else
DIFFERENT = {
    # the mask of process 1 is CMASK; lseek() takes a negative offset, the write at it then fails
    "args": [("umask/1 2", "umask/1 22"), ("lseek/bad E22", "lseek/bad -200000"), ("write 1", "write E22"),
             ("lseek/end 100000", "lseek/end 0")],
    # wait4() with a bad address for the status fails before the child is collected
    "proc": [("children 4", "children 5")],
    # process 1 and its children have group 0; setlogin() returns the error of copyinstr()
    "ids": [("gid 1", "gid 0"), ("egid 1", "egid 0"), ("setlogin long E63", "setlogin long E2")],
    # copyinstr() of PL500 gives ENOENT for a path longer than MAXPATHLEN, and truncate() takes a negative length
    "dir": [("path of 300 E63", "path of 300 E2"),
            # the superuser may link a directory; with the second link rmdir() of PL500 refuses it
            ("unlink directory E1", "unlink directory 0"), ("rmdir 0", "rmdir E66"), ("gone E2", "gone 0")],
    "file": [("truncate negative E22", "truncate negative 0")],
    # the zombie of PL500 keeps its exit status and rusage where the process group was (union p_un of struct proc),
    # so wait4(-pgrp) finds no child that has ended: ECHILD
    "pgrp": [("ends 1", "ends 0"), ("status 512", "status 4479"), ("ends 1", "ends 0"), ("status 512", "status 4479")],
    # checkpath() of PL500
    "link": [("rename into itself E22", "rename into itself E17")],
    # the line is taken out of the program (EDITS)
    "exec": [("args efault E14", None)],
}
# name -> [(text of the source, text in its place)]
EDITS = {
    # a user program of the kernel runs with both interrupts enabled (FCW 1800), under m8krun without: 1800 is the
    # normal state here and sigreturn() takes it; the forbidden change is to switch them off
    "sigret": [('try("interrupts", 0x1800);', 'try("interrupts", 0);')],
    # PL500 (upstream 2.11BSD too) goes on to load the new image when argv cannot be read, and then returns the
    # error into it: the caller is lost
    "exec": [('\tc("args efault", execve(argv[0], (char **)0x8000, envs));\n', "")],
    # SIGCHLD without SA_RESTART ends a wait4() that sleeps with EINTR, and here the second child stops while its
    # parent already waits for it; m8krun is never in wait4() at that moment
    "pgrp": [("\tsignal_(SIGCHLD, catch);\n",
              "\t{ int v[4]; v[0] = (int)catch; v[1] = v[2] = 0; v[3] = 2; sigaction(SIGCHLD, v, (int *)0); }\n")],
}


def edited(builder, name):
    """the program of tests/data/bsd/name.c with its EDITS"""
    with open(os.path.join(bsdutil.DATA, name + ".c"), encoding="ascii") as f:
        text = f.read()
    for old, new in EDITS[name]:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    if name == "sigret":
        shutil.copy(os.path.join(bsdutil.DATA, "z8ctx.h"), builder.dir)
    path = os.path.join(builder.dir, name + ".c")
    with open(path, "w", encoding="ascii") as f:
        f.write(text)
    obj = tc.compile(path, builder.dir, builder.tools, opt=True, defines=["z8001"]).path
    return tc.link([obj] + builder.common, os.path.join(builder.dir, name), builder.tools, separate=True).path


@pytest.fixture(scope="module")
def outputs(tmp_path_factory, c1tools):
    built = Built(tmp_path_factory.mktemp("kbsd"))
    builder = bsdutil.Builder(tmp_path_factory.mktemp("bsd"))
    files = {"/etc/init": built.lib.program("init", [DATA + "/init.c"])}
    for name in NAMES:
        if name in EDITS:
            files["/bin/" + name] = edited(builder, name)
        elif name in OVERLAYS:
            files["/bin/" + name] = builder.overlaid(name, [name], OVERLAYS[name])
        else:
            files["/bin/" + name] = builder.program(name)
    return kmem.run(built.dir + "/run", built.kernel, files, [(n, []) for n in NAMES], timeout=900)


@pytest.mark.parametrize("name", NAMES)
def test_program(outputs, name):
    status = dict(line.split() for line in outputs.file("/out/status").splitlines())
    want = bsdutil.expected(name).decode("latin-1").splitlines()
    for old, new in DIFFERENT.get(name, []):
        at = want.index(old)
        want[at:at + 1] = [new] if new is not None else []
    assert outputs.file("/out/" + name).splitlines() == want
    assert status[name] == "0000"
