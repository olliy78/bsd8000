"""`m8krun --abi bsd` keeps the guest inside its mounted directories, and its processes end with it (plan M1.5)."""
import os
import shutil
import signal
import subprocess
import time

import pytest

import bsdutil
from bsdprog import build             # noqa: F401 (fixture)

pytestmark = pytest.mark.system


def snapshot(top):
    """everything below `top` that a guest call could change"""
    out = {}
    for directory, dirs, files in os.walk(top):
        for n in [""] + dirs + files:
            path = os.path.join(directory, n)
            st = os.lstat(path)
            data = None
            if os.path.isfile(path) and not os.path.islink(path):
                with open(path, "rb") as f:
                    data = f.read()
            out[os.path.relpath(path, top)] = (st.st_mode, st.st_uid, st.st_gid, st.st_mtime_ns, st.st_nlink, data)
    return out


@pytest.fixture
def tree(tmp_path):
    """w: the mounted directory, outside: what no guest may touch, other: a second mounted directory"""
    for n in ("w", "outside", "other", "w/sub"):
        (tmp_path / n).mkdir()
    for n in ("secret", "keep"):
        (tmp_path / "outside" / n).write_text("SECRET %s\n" % n)
    (tmp_path / "w" / "own").write_text("own\n")
    return tmp_path


def test_names_cannot_leave(build, tree):
    w, outside = tree / "w", tree / "outside"
    os.symlink(str(outside / "secret"), w / "hostfile")
    os.symlink(str(outside), w / "hostdir")
    os.symlink("../outside/secret", w / "relfile")
    os.symlink("../outside", w / "reldir")
    os.symlink("hostdir", w / "chain")
    os.symlink("/../../.." + str(outside), w / "dots")
    ways = ["hostfile", "hostdir", "relfile", "reldir", "chain", "dots", "hostdir/secret", "reldir/secret",
            "chain/keep", "dots/secret", "../outside/secret", "../outside", str(outside / "secret"), str(outside),
            "../" * 30 + str(outside / "secret")[1:], "/w/../.." + str(outside)]
    before = snapshot(outside)
    r = bsdutil.run(build("confine"), w, ways)
    assert r.returncode == 0, r.stdout
    assert b"SECRET" not in r.stdout and b"secret reached" not in r.stdout, r.stdout.decode("latin-1")
    assert snapshot(outside) == before
    assert r.stdout.count(b"== ") == len(ways)


def test_directory_replaced_by_a_link(build, tree):
    (tree / "outside" / "e").mkdir()
    (tree / "outside" / "e" / "secret").write_text("SECRET below\n")
    before = snapshot(tree / "outside")
    r = bsdutil.run(build("escape"), tree / "w")
    assert r.stdout.decode("latin-1").splitlines() == bsdutil.expected("escape").decode("latin-1").splitlines()
    assert snapshot(tree / "outside") == before


def test_refused_calls(build, tree):
    w = tree / "w"
    r = bsdutil.run(build("refused"), w, mounts={"/m": tree / "other"})
    assert r.stdout.decode("latin-1").splitlines() == bsdutil.expected("refused").decode("latin-1").splitlines()
    assert r.returncode == 0
    for n in os.listdir(w):
        st = os.lstat(w / n)
        assert not st.st_mode & 0o7000 or n == "sub", (n, oct(st.st_mode))
        assert st.st_uid == os.getuid() and st.st_gid in (os.getgid(), os.stat(tree).st_gid), n
    assert not os.path.exists(w / "dev") and not os.path.exists(w / "blk")
    assert os.listdir(tree / "other") == []


def processes(marker):
    """pids of the processes whose command line holds `marker`"""
    found = []
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                with open("/proc/%s/cmdline" % pid, "rb") as f:
                    if marker in f.read():
                        found.append(int(pid))
            except OSError:
                pass
    return found


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
def test_processes_end_with_the_supervisor(build, tmp_path, sig):
    program = build("orphan")
    w = tmp_path / "w"
    w.mkdir()
    shutil.copy(program, w / "orphan")
    marker = ("/w=%s" % w).encode()
    p = subprocess.Popen([bsdutil.m8krun(), "--abi", "bsd", "-m", "/w=%s" % w, "--", "/w/orphan"], cwd=w,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=True)
    try:
        assert p.stdout.readline() == b"ready now\n"
        assert len(processes(marker)) == 5              # the supervisor and four guest processes
        p.send_signal(sig)
        assert p.wait(timeout=30) == 128 + sig
        end = time.monotonic() + 10
        while processes(marker) and time.monotonic() < end:
            time.sleep(0.05)
        assert processes(marker) == []
    finally:
        for pid in processes(marker):
            os.kill(pid, signal.SIGKILL)
        p.wait()
