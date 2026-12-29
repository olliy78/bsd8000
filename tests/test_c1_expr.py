"""Every operator with every pair of types (tests/c1model.py): programs compiled with stage 1 print what an
independent model of the C rules of PL500 expects."""
import concurrent.futures

import pytest

import c1model
import c1util
import tc

pytestmark = pytest.mark.system
SEED = 1
PROGRAMS = 5


def differences(tools, directory, seed=SEED, opt=False, select=None):
    """-> (names of the cases with wrong output, number of cases); a compiler error fails"""
    cases = c1model.cases(seed)
    if select:
        cases = [c for c in cases if select(c)]

    def one(part):
        n, (files, expected) = part
        program = c1util.build(tools, directory / str(n), files, opt=opt, jobs=1)
        output = c1util.run(program, directory).split()
        assert len(output) == len(expected)
        return [name for (name, e), got in zip(expected, output) if str(e) != got]

    with concurrent.futures.ThreadPoolExecutor(min(PROGRAMS, tc.default_jobs())) as pool:
        wrong = [name for part in pool.map(one, enumerate(c1model.programs(cases))) for name in part]
    return sorted(set(wrong)), len(cases)


def test_operators_and_types(c1tools, tmp_path):
    wrong, count = differences(c1tools, tmp_path)
    assert count > 1100
    cases = {c.name: c for c in c1model.cases(SEED)}
    assert not wrong, "%d of %d cases\n%s" % (len(wrong), count, "".join(cases[n].text() for n in wrong[:5]))


# ---- counter-checks: a c1 with one deliberate fault must be noticed, and by the cases that concern it

def types_of(case, names):
    declared = {d.split(" v")[0].replace("static ", "").replace("register ", "") for d in case.decl}
    return bool(declared & set(names))


FAULTS = {
    "sign extension": ("z8001/c14.c", "\tif (k==UBYTE)\n\t\treturn(tnode(UTOC, UNSIGN, p, TNULL));\n\treturn(tnode(ITOC",
                       "\tif (k)\n\t\treturn(tnode(UTOC, UNSIGN, p, TNULL));\n\treturn(tnode(ITOC", ("char",)),
    "unsigned division": ("c12.c", "tree->t.op += UDIV - DIVIDE;", ";", ("unsigned", "unsigned char")),
    "unsigned comparison": ("z8001/c13.c", 'z_jugt[] = "jp\\tugt"', 'z_jugt[] = "jp\\tgt"',
                            ("unsigned", "unsigned char", "unsigned long")),
    "unsigned shift": ("c12.c", "\t\tif (uns(tree->t.tr1) || uns(tree->t.tr2)) {", "\t\tif (0) {",
                            ("unsigned", "unsigned char", "unsigned long")),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_faults_are_noticed(seed, c1tools, tmp_path, fault):
    path, old, new, types = FAULTS[fault]
    broken = c1tools.replace(c1=tc.build_c1(seed, str(tmp_path / "c1"), edits={path: [(old, new)]}, opt=False))
    wrong, _ = differences(broken, tmp_path / "t")
    cases = {c.name: c for c in c1model.cases(SEED)}
    assert wrong and any(types_of(cases[n], types) for n in wrong), wrong
