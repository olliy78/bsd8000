"""The chain with the new as: as assembles itself, and cpp, c0, c1, c2 and ld assembled and linked by the new as and
ld do what those assembled by the seed as do."""
import os

import pytest

import aout
import c1util
import tc

pytestmark = pytest.mark.system

PROGRAM = {
    "t.c": '#include <stdio.h>\n#define TWICE(x) ((x)+(x))\nstruct s { int a; long b; } v = { 3, 100000L };\n'
           "long sum_of_a_structure(p) struct s *p; { register int i; long n = 0;\n"
           "for (i = 0; i < TWICE(p->a); i++) n += p->b / (i + 1); return(n); }\n"
           'main() { switch (v.a) { case 3: printf("%ld\\n", sum_of_a_structure(&v)); break; default: puts("no"); } }\n',
}


def read(path):
    with open(path, "rb") as f:
        return f.read()


def test_as_assembles_itself(c1tools, tmp_path):
    first = c1tools.as_                                         # assembled by the seed as
    second = tc.build_as(c1tools, str(tmp_path / "2"), cache=None)
    third = tc.build_as(c1tools.replace(as_=second), str(tmp_path / "3"), cache=None)
    assert read(second) == read(third)
    a, b = aout.read(read(first)), aout.read(read(second))
    assert (a.text, a.data, a.bss) == (b.text, b.data, b.bss)
    modules = [os.path.join("obj-as", os.path.dirname(m), os.path.basename(m)[:-2] + ".o") for m in tc.TOOLS["as"][0]]
    for o in modules:
        assert read(str(tmp_path / "2" / o)) == read(str(tmp_path / "3" / o)), o
    text, data, bss = tc.sizes(second)
    print("sizes of as", text, data, bss)
    assert data + bss < 57344


def test_the_tools_of_the_new_chain(c1tools, tmp_path):
    """the same compilers and ld, once assembled by the seed as and once by the new one"""
    old = c1tools.replace(as_=tc.Toolset.seed().as_, newas=False)
    made = {}
    for name, tools in (("old", old), ("new", c1tools)):
        d = str(tmp_path / name)
        made[name] = tools.replace(as_=c1tools.as_, newas=True, c0=tc.build_c0(tools, d), c1=tc.build_c1(tools, d),
                                   c2=tc.build_c2(tools, d), cpp=tc.build_cpp(tools, d))
        made[name + "ld"] = tc.build_ld(tools, d)
    source = c1util.write(tmp_path, PROGRAM)[0]
    outputs = {}
    for name in ("old", "new"):
        d = str(tmp_path / ("out-" + name))
        s = tc.compile(source, d, made[name], opt=True, stop="s", cache=None)
        o = tc.compile(source, d, made[name], opt=True, cache=None)
        out = os.path.join(d, "a.out")
        tc.link([o.path], out, c1tools.replace(newld=made[name + "ld"]), cache=None)
        outputs[name] = (read(s.path), read(o.path), read(out))
        assert c1util.run(out, d) == "244999\n"
    assert outputs["old"] == outputs["new"]
