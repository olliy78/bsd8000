"""The compiler passes compiled with the optimizer work as before; c2 is a fixed point; c2 ends on every input of the
corpus (the limit is CPU time)."""
import concurrent.futures
import os
import shutil

import pytest

import c2util
import tc
from test_c0_corpus import EXPECTED, TEST

pytestmark = pytest.mark.system
ACCEPTED = sorted(n for n, message in EXPECTED.items() if message is None and n != "tpr.c")
DATA = os.path.join(tc.env.ROOT, "tests", "data", "c1")


def text(path):
    with open(path, encoding="latin-1") as f:
        return f.read()


def modules():
    """(source, keywords of tc.compile) of c0, c1 and c2"""
    out = [(os.path.join(tc.CCOM, n), {"defines": ["z8001"]}) for n in tc.C0_MODULES]
    edits = tc.C1_BOOTSTRAP_EDITS
    out += [(os.path.join(tc.CCOM, n), {"defines": ["z8001"],
                                        "edits": {k: v for k, v in edits.items() if k in (n, "c1.h")}})
            for n in tc.C1_MODULES]
    out += [(os.path.join(tc.C1DIR, n), {"defines": ["z8001"], "includes": [tc.CCOM], "edits": {"i0/c1.h": edits["c1.h"]}})
            for n in tc.C1_Z8001]
    out += [(os.path.join(tc.C2DIR, n), {"defines": ["z8001"], "includes": [tc.C2DIR]}) for n in tc.C2_MODULES]
    return out


@pytest.fixture(scope="module")
def corpus(c1tools, tmp_path_factory):
    """[(name, assembler text of c1)] of the compiler itself, the test programs of ccom and tests/data/c1"""
    base = tmp_path_factory.mktemp("corpus")
    sources = modules() + [(os.path.join(TEST, n), {"includes": [tc.CCOM]}) for n in ACCEPTED]
    sources += [(os.path.join(DATA, n), {}) for n in sorted(os.listdir(DATA)) if n.endswith(".c")]

    def one(item):
        number, (source, kw) = item
        r = tc.compile(source, str(base / str(number)), c1tools, stop="s", **kw)
        return "%d_%s" % (number, os.path.basename(source)), text(r.path)

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        return list(pool.map(one, enumerate(sources)))


def optimize_all(c2, corpus, directory):
    def one(item):
        name, source = item
        return c2util.run(c2, directory / name, source)[0]

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        return list(pool.map(one, corpus))


def test_c2_is_a_fixed_point(c1tools, corpus, tmp_path):
    """c2 compiled by stage 1 with -O, optimizing itself with the first c2, gives the output of the first c2 on every
    input; so does the third one.  Every run of the corpus ends within the CPU limit."""
    first = optimize_all(c1tools.c2, corpus, tmp_path / "1")
    second = tc.build_c2(c1tools, str(tmp_path / "s2"), opt=True)
    third = tc.build_c2(c1tools.replace(c2=second), str(tmp_path / "s3"), opt=True)
    for name, c2 in (("second", second), ("third", third)):
        out = optimize_all(c2, corpus, tmp_path / name)
        different = [n for (n, _), a, b in zip(corpus, first, out) if a != b]
        assert not different, "%s c2: %s" % (name, different)
    assert sum(len(a) for a in first) < sum(len(s) for _, s in corpus)


def test_the_loop_of_the_first_c2_ends(c1tools, tmp_path):
    """the first c2 never finishes c00.c with this statement in it (tools/tc.py, PDP11_EDITS)"""
    edits = {n: list(v) for n, v in tc.BOOTSTRAP_EDITS.items()}
    edits["c00.c"].append(("\t\trealc = cval;\n\t\tcval = realc;", "\t\tcval = *(char *)&cval;"))
    r = tc.compile(os.path.join(tc.CCOM, "c00.c"), str(tmp_path), c1tools, stop="s", edits=edits)
    out, _ = c2util.run(c1tools.c2, tmp_path / "c2", text(r.path))
    assert len(out) > 1000
