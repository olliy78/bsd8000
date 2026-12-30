"""switch with case values over the whole range of 16 bits (table, search and hash form of c1), run under m8krun."""
import random

import pytest

import tc

pytestmark = pytest.mark.system


def functions(seed):
    """-> (C text, expected output) of six functions, each called with its case values, their neighbours and the same
    values with bit 15 inverted"""
    rnd = random.Random(seed)
    text, calls, expected = [], [], []
    for f in range(6):
        n = rnd.choice([3, 5, 9, 12, 17, 30, 60])
        values = [rnd.sample(range(65536), n), [(65536 - n // 2 + k) % 65536 for k in range(n)],
                  [32768 - n // 2 + k for k in range(n)], rnd.sample(range(32768, 65536), n)][f % 4]
        probes = values + [(v + 1) % 65536 for v in values] + [v ^ 32768 for v in values]
        text.append("f%d(x) { switch (x) { %s } return (-1); }" %
                    (f, " ".join("case 0%o: return (%d);" % (v, k) for k, v in enumerate(values))))
        text.append("int p%d[] = { %s };" % (f, ", ".join("0%o" % v for v in probes)))
        calls.append('for (i = 0; i < %d; i++) printf("%%d ", f%d(p%d[i])); printf("\\n");' % (len(probes), f, f))
        expected.append("".join("%d " % (values.index(v) if v in values else -1) for v in probes) + "\n")
    return "#include <stdio.h>\n%s\nmain() { register int i; %s return (0); }\n" % ("\n".join(text), "\n".join(calls)), "".join(expected)


@pytest.mark.parametrize("opt", [False, True])
@pytest.mark.parametrize("number", [1, 2, 3, 4])
def test_random_case_values(c1tools, tmp_path, number, opt):
    text, expected = functions(number)
    (tmp_path / "s.c").write_text(text)
    r = tc.compile(str(tmp_path / "s.c"), str(tmp_path / "o"), c1tools, opt=opt)
    out = str(tmp_path / "s")
    tc.link([r.path], out, c1tools, separate=True)
    assert tc.run_guest(out, [], str(tmp_path)) == (0, expected)


def test_without_the_correction_the_test_fails(c1tools, tmp_path):
    """c1 as the seed compiler builds it from the text of PL500: negative case values are never reached"""
    old = tc.build_c1(tc.Toolset.seed(), str(tmp_path / "c1"), edits={"c11.c": [
        ("breq((int)(((long)swp->swval & 0177777L)/tabs),", "breq((int)((unsigned)swp->swval/tabs),")]})
    wrong = 0
    for number in (1, 2, 3, 4):
        text, expected = functions(number)
        (tmp_path / "s.c").write_text(text)
        tools = c1tools.replace(c1=old)
        r = tc.compile(str(tmp_path / "s.c"), str(tmp_path / "o"), tools)
        out = str(tmp_path / "s")
        tc.link([r.path], out, tools, separate=True)
        status, output = tc.run_guest(out, [], str(tmp_path))
        assert status == 0
        wrong += output != expected
    assert wrong
