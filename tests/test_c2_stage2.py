"""c0 and c1 compiled by stage 1 with -O work as the unoptimised ones."""
import concurrent.futures
import os

import pytest

import c0util
import tc
from test_c2_self import ACCEPTED, TEST, modules, text

pytestmark = pytest.mark.system


def test_optimized_compiler_is_the_same(c1tools, tmp_path):
    """c0 and c1 compiled by stage 1 with -O write what the unoptimised ones write"""
    plain = c1tools.replace(c0=tc.build_c0(c1tools, str(tmp_path / "p0"), opt=False),
                            c1=tc.build_c1(c1tools, str(tmp_path / "p1"), opt=False))
    fast = c1tools.replace(c0=tc.build_c0(c1tools, str(tmp_path / "f0"), opt=True),
                           c1=tc.build_c1(c1tools, str(tmp_path / "f1"), opt=True))
    for a, b in ((plain.c0, fast.c0), (plain.c1, fast.c1)):
        assert tc.sizes(b)[0] < tc.sizes(a)[0]
    sources = modules()[:len(tc.C0_MODULES)] + [(os.path.join(TEST, n), {"includes": [tc.CCOM]}) for n in ACCEPTED]

    def one(item):
        number, (source, kw) = item
        results = []
        for label, tools in (("p", plain), ("f", fast)):
            where = str(tmp_path / label / str(number))
            r = tc.compile(source, where, tools, stop="c0", cache=None, **kw)
            code, messages = c0util.code(r), r.messages
            asm = text(tc.compile(source, where, tools, stop="s", cache=None, **kw).path)
            results.append((code, messages, asm))
        return os.path.basename(source) if results[0] != results[1] else None

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        assert [n for n in pool.map(one, enumerate(sources)) if n] == []
