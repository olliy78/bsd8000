"""Shared by tests/test_commands_*.py (plan M4.5): build commands with tools/cmdbuild.py, install them into a root tree and
run them there under m8krun --abi bsd."""
import dataclasses
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess

import bsdutil
import cmdbuild
import tc

PATH = "/bin:/usr/bin:/usr/ucb:/sbin:/usr/sbin:/etc"


# everything the stage 2 tools are made from
INPUTS = ("usr/include", "usr/src/lib", "usr/src/bin", "usr/src/usr.bin", "usr/src/usr.lib", "usr/src/sys/h",
          "usr/src/sys/z8001", "usr/src/sys/pdp", "tools")


def fingerprint():
    h = hashlib.sha256()
    for top in INPUTS:
        for directory, dirs, names in os.walk(os.path.join(tc.env.ROOT, top)):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for n in sorted(names):
                path = os.path.join(directory, n)
                if os.path.isfile(path):
                    with open(path, "rb") as f:
                        data = f.read()
                    h.update(b"%s %d " % (os.fsencode(os.path.relpath(path, tc.env.ROOT)), len(data)) + data)
    return h.hexdigest()


def toolset():
    """the stage 2 tools, built once: the test files run in parallel and share work/cmd-stages.  Even with every
    result in the cache tc.Toolset.stage2() takes most of a minute, so it is skipped while no input has changed."""
    os.makedirs(tc.WORK, exist_ok=True)
    stamp = os.path.join(tc.WORK, "cmd-stages.json")
    with open(os.path.join(tc.WORK, "cmd-stages.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        key = fingerprint()
        try:
            with open(stamp) as f:
                saved = json.load(f)
            if saved["key"] == key and all(os.path.exists(v) for k, v in saved["tools"].items()
                                           if isinstance(v, str) and k != "abi"):
                return tc.Toolset(**saved["tools"])
        except (OSError, ValueError, KeyError):
            pass
        tools = tc.Toolset.stage2(os.path.join(tc.WORK, "cmd-stages"), jobs=3)
        with open(stamp, "w") as f:
            json.dump({"key": key, "tools": dataclasses.asdict(tools)}, f)
        return tools


@dataclasses.dataclass
class Out:
    status: int
    out: str
    err: str


class System:
    """the programs `names` of cmdbuild.PROGRAMS installed below `directory`/root"""

    def __init__(self, directory, names, edits=None, tools=None):
        self.builder = cmdbuild.Builder(directory, tools or toolset(), jobs=3, edits=edits)
        self.entries = self.builder.install(names)
        self.root = os.path.join(self.builder.dir, "root")

    def command(self, cwd, argv, options=()):
        cmd = [bsdutil.m8krun(), "--abi", "bsd", "-r", self.root, "-m", "/w=%s" % cwd, "--clean-env",
               "-e", "PATH=" + PATH, "-e", "HOME=/root"]
        return cmd + list(options) + ["--"] + list(argv)

    def run(self, cwd, argv, stdin="", timeout=60, options=()):
        """argv[0] is a path in the guest or a name looked up in PATH; cwd (a host directory) is /w"""
        argv = list(argv)
        if "/" not in argv[0]:
            argv[0] = self.where(argv[0])
        # a session of its own: after a timeout the processes of the guest are ended too
        with subprocess.Popen(self.command(cwd, argv, options), cwd=str(cwd), stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True) as proc:
            try:
                out, err = proc.communicate(stdin.encode("latin-1"), timeout=timeout)
            except BaseException:
                os.killpg(proc.pid, signal.SIGKILL)
                raise
        return Out(proc.returncode, out.decode("latin-1"), err.decode("latin-1"))

    def sh(self, cwd, script, stdin="", **kw):
        with open(os.path.join(str(cwd), ".script"), "w", encoding="latin-1") as f:
            f.write(script)
        return self.run(cwd, ["/bin/sh", "/w/.script"], stdin=stdin, **kw)

    def where(self, name):
        for d in PATH.split(":"):
            if d + "/" + name in self.entries:
                return d + "/" + name
        raise KeyError(name + " is not installed")


def files(directory, contents):
    """write {name: str or bytes} below `directory`"""
    for name, data in contents.items():
        path = os.path.join(str(directory), name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data.encode("latin-1") if isinstance(data, str) else data)


def read(directory, name):
    with open(os.path.join(str(directory), name), "rb") as f:
        return f.read().decode("latin-1")


def case(system, tmp_path, argv, status, out=None, err="", contents=None, stdin=""):
    """one call: exit status, standard output (None: not compared) and standard error (a part of it, "" means empty)"""
    files(tmp_path, contents or {})
    got = system.run(tmp_path, argv, stdin=stdin)
    assert got.status == status, got
    if out is not None:
        assert got.out == out, got
    if err:
        assert err in got.err, got
    else:
        assert got.err == "", got
    return got
