"""conf/config (plan M3.2): for a description without "Z8001 YES" the output is byte for byte that of the script of
PL500; for conf/BSD8000 it is the directory of a BSD 8000 kernel."""
import os
import shutil
import subprocess

import pytest

import env

SYS = os.path.join(env.ROOT, "usr", "src", "sys")


def original():
    """the config script of PL500"""
    return subprocess.run(["git", "-C", env.ROOT, "show", "pl500:usr/src/sys/conf/config"], capture_output=True,
                          check=True).stdout


def configure(where, machine, script=None):
    """run config on a copy of usr/src/sys -> the copy"""
    top = os.path.join(str(where), "sys")
    shutil.copytree(SYS, top, symlinks=True)
    conf = os.path.join(top, "conf")
    if script is not None:
        with open(os.path.join(conf, "config"), "wb") as f:
            f.write(script)
    r = subprocess.run(["sh", "config", machine], cwd=conf, capture_output=True, text=True)
    assert r.returncode == 0, (r.stdout, r.stderr)
    return top


def snapshot(top, directories):
    """{path: bytes or link target} of what config writes"""
    out = {"machine": os.readlink(os.path.join(top, "machine"))}
    for d in directories:
        for name in sorted(os.listdir(os.path.join(top, d))):
            path = os.path.join(top, d, name)
            if os.path.isfile(path) and not (d == "conf" and name == "config"):
                with open(path, "rb") as f:
                    out[d + "/" + name] = f.read()
    return out


@pytest.mark.parametrize("machine", ["GENERIC", "EXAMPLE"])
def test_other_descriptions_as_in_pl500(tmp_path, machine):
    new = snapshot(configure(tmp_path / "new", machine), [machine, "h", "conf"])
    old = snapshot(configure(tmp_path / "old", machine, original()), [machine, "h", "conf"])
    assert new[machine + "/Makefile"] and sorted(new) == sorted(old)
    assert [n for n in new if new[n] != old[n]] == []


def test_counter_a_changed_line_is_seen(tmp_path):
    script = original()
    assert b"echo \"OPTS=$OPTS\"" in script
    changed = script.replace(b"echo \"OPTS=$OPTS\"", b"echo \"OPTS= $OPTS\"")
    new = snapshot(configure(tmp_path / "new", "GENERIC"), ["GENERIC"])
    old = snapshot(configure(tmp_path / "old", "GENERIC", changed), ["GENERIC"])
    assert [n for n in new if new[n] != old[n]] == ["GENERIC/Makefile"]


def test_bsd8000(tmp_path):
    top = configure(tmp_path, "BSD8000")
    build = os.path.join(top, "BSD8000")

    def read(*path):
        with open(os.path.join(top, *path), encoding="latin-1") as f:
            return f.read()

    assert os.readlink(os.path.join(top, "machine")) == "z8001"
    names = set(os.listdir(build))
    assert {"Makefile", "Make.sys", "Make.z8001", "param.c", "ioconf.c", "vers.c"} <= names
    # nothing of the PDP-11: no spl scripts, no boot code
    assert not [n for n in names if "SPL" in n.upper() or n.startswith("boot") or n in ("Make.pdp", "newvers.sh")]
    with open(os.path.join(SYS, "conf", "Make.z8unix"), encoding="latin-1") as f:
        assert read("BSD8000", "Makefile").endswith(f.read())
    assert "SPLFIX" not in read("BSD8000", "Make.sys") and "${AS} -u -o $*.o $*.s" in read("BSD8000", "Make.sys")
    assert read("BSD8000", "vers.c") == 'char version[] = "2.11 BSD UNIX (BSD 8000): BSD8000\\n";\n'
    param = read("BSD8000", "param.c")
    for line in ("int\thz = 50;", "#define\tMAXUSERS 6", "#define\tNBUF 32"):
        assert line in param, line
    assert read("BSD8000", "Makefile").startswith("OPTS=-DBSD8000 -DUCB_CLIST\n")      # no INET, no QUOTA
