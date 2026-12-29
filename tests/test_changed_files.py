"""doc/changed_files.txt lists exactly the imported originals that are modified or deleted since the tag pl500."""
import os
import subprocess

from conftest import ROOT

IMPORTED = ("usr", "sys", "VERSION")


def changed(repo, tag="pl500", paths=IMPORTED):
    """modified or deleted files below `paths` of the working tree compared with `tag` (new files are fine)"""
    r = subprocess.run(["git", "-C", repo, "diff", "--name-status", "--no-renames", tag, "--"] + list(paths),
                       capture_output=True, text=True, check=True)
    return {line.split("\t", 1)[1] for line in r.stdout.splitlines() if not line.startswith("A")}


def listed(path):
    with open(path) as f:
        return {line.strip() for line in f if line.strip() and not line.startswith("#")}


def test_list_matches_the_tree():
    assert changed(ROOT) == listed(os.path.join(ROOT, "doc", "changed_files.txt"))


def test_modified_and_deleted_are_seen(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@localhost"] + list(args),
                       check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "usr").mkdir()
    for n in ("same", "mod", "gone"):
        (tmp_path / "usr" / n).write_text(n)
    git("add", ".")
    git("commit", "-qm", "import")
    git("tag", "pl500")
    (tmp_path / "usr" / "mod").write_text("changed")
    os.unlink(tmp_path / "usr" / "gone")
    (tmp_path / "usr" / "new").write_text("new")
    (tmp_path / "other").write_text("new")
    git("add", "usr/new")
    assert changed(str(tmp_path), paths=("usr",)) == {"usr/mod", "usr/gone"}
