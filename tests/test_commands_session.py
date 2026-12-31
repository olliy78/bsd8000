"""A scripted session of about 60 lines that uses many commands of plan M4.5 together."""
import os

import pytest

import cmdutil

pytestmark = pytest.mark.system

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "commands", "session.sh")
NAMES = ["basename", "cat", "chmod", "cmp", "cp", "dd", "diff", "du", "echo", "ed", "egrep", "expr", "find", "grep", "head",
         "ln", "ls", "make", "mkdir", "mv", "od", "pwd", "rm", "sed", "sh", "sleep", "sort", "tail", "tee", "test", "touch",
         "tr", "uniq", "wc"]

WANT = """== setup
/w/project
doc:
words.bak

src:
words
== text
apple 1
apple 12
cherry 20
fig 5
pear 3
cherry 20
apple 12
fig 5
   2 apple
   1 cherry
   1 fig
   1 pear
2
pear 3
fig 5
       5      10      40 src/words
apple 1
cherry 20
APPLE 12
total 41
== compare
same
3c3
< fig 5
---
> kiwi 5
status 1
== files
       2
plain
./doc/words
./src/words
       5
copied
a_note_with_a_name_longer_than_fourteen_characters
words
== make
sort src/words | tee report >/dev/null
`report' is up to date.
apple 1
== loop
      30 many
0000000    l   i   n   e       2   7  \\n   l   i   n   e       2   8  \\n
matched
== jobs
waiting
from the job
line 28
line 29
.script
== done
leaving
"""


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    return cmdutil.System(tmp_path_factory.mktemp("sys"), NAMES)


def session(system, tmp_path):
    with open(SCRIPT) as f:
        script = f.read()
    got = system.sh(tmp_path, script, timeout=60)
    assert (got.status, got.err) == (0, ""), got
    assert got.out == WANT, got.out
    assert not (tmp_path / "project").exists()


def test_session(system, tmp_path):
    session(system, tmp_path)


def test_session_is_long():
    with open(SCRIPT) as f:
        assert len(f.read().splitlines()) >= 60
