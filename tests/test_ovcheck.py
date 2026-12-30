"""tools/ovcheck.py (plan M1.3): the ways from a function of the base into an overlay."""
import subprocess
import sys
import os

import pytest

import ovutil
import tc

pytestmark = pytest.mark.system
TOOL = os.path.join(tc.env.ROOT, "tools", "ovcheck.py")


@pytest.fixture(scope="module")
def program(c1tools, tmp_path_factory):
    d = str(tmp_path_factory.mktemp("k"))
    names = ["kbase.c", "kfall.s", "kov.c"]
    objs = ovutil.objects(c1tools, d + "/o", {n: ovutil.source(n) for n in names})
    return ovutil.link(c1tools, objs, d + "/unix", names[:2], [names[2:]])


def check(program, *args):
    """-> (exit status, lines)"""
    r = subprocess.run([sys.executable, TOOL, program] + list(args), capture_output=True, text=True, timeout=300)
    assert not r.stderr or r.returncode == 2, r.stderr
    return r.returncode, r.stdout.splitlines()


def roots(*names):
    return [a for n in names for a in ("--root", n)]


def test_a_clean_root(program):
    assert check(program, *roots("clean", "leaf")) == (0, [])


@pytest.mark.parametrize("root, way", [("direct", "_direct"), ("chain", "_chain -> _mid -> _direct"),
                                       ("falls", "_falls -> _under"), ("asmjr", "_asmjr -> _under")])
def test_a_way_into_an_overlay(program, root, way):
    status, lines = check(program, *roots(root))
    assert status == 1 and len(lines) == 1, (status, lines)
    head, _, tail = lines[0].partition(": ")
    assert head == "leaves the base" and tail.startswith(way + ": ") and tail.endswith("goes to _ovf (overlay 1)"), lines


def test_indirect_calls(program):
    status, lines = check(program, *roots("indirect"))
    assert status == 3 and len(lines) == 1 and lines[0].startswith("cannot follow: _indirect: "), (status, lines)
    assert check(program, *roots("indirect"), "--allow", "indirect") == (0, [])


def test_a_switch(program):
    """a dense switch of c1 jumps through a table: reported, though its cases are in the function; the calls in the
    cases are followed all the same"""
    status, lines = check(program, *roots("sw"))
    assert status == 3 and len(lines) == 1 and lines[0].startswith("cannot follow: _sw: "), (status, lines)
    assert "jump through" in lines[0]
    assert check(program, *roots("sw"), "--allow", "sw") == (0, [])


def test_everything_from_main(program):
    status, lines = check(program, *roots("main"))
    assert status == 1
    assert [l for l in lines if "_main -> _chain -> _mid -> _direct" in l], lines


def test_roots_file_and_overlay_root(program, tmp_path):
    f = tmp_path / "roots"
    f.write_text("# interrupt level\nclean leaf\novf  # in the overlay\n")
    assert check(program, "--roots", str(f)) == (1, ["leaves the base: ovf is itself in overlay 1"])


def test_wrong_use(program, tmp_path):
    assert check(program, *roots("nothing"))[0] == 2
    assert check(program)[0] == 2
    (tmp_path / "x").write_bytes(b"no program")
    assert check(str(tmp_path / "x"), *roots("main"))[0] == 2


def test_map(program):
    status, lines = check(program, "--map")
    text = "\n".join(lines)
    assert status == 0 and "overlay 1: 4096 bytes" in text and " thunk " in text and "_ovf (overlay 1)" in text, text
    assert [l for l in lines if l.endswith(" _chain")] and [l for l in lines if l.endswith(" ~ovf")], text


def test_counter_fall_through(program, tmp_path):
    """an ovcheck that does not follow a function into the next one misses the way of falls()"""
    with open(TOOL) as f:
        text = f.read()
    old = "reached.add(self.starts[i + 1])"
    assert old in text
    broken = tmp_path / "ovcheck.py"
    broken.write_text(text.replace(old, "pass"))
    env = dict(os.environ, K1520EMU=tc.env.emulator())
    (tmp_path / "ovcheck").symlink_to(os.path.join(tc.env.ROOT, "tools", "ovcheck"))
    for name in ("aout.py", "env.py"):
        (tmp_path / name).symlink_to(os.path.join(tc.env.ROOT, "tools", name))
    r = subprocess.run([sys.executable, str(broken), program, "--root", "falls"], capture_output=True, text=True,
                       env=env, timeout=300)
    assert r.returncode == 0, (r.stdout, r.stderr)
