"""Programs linked by the ld of 2.11BSD (plan M1.1): the image is that of the seed ld, they work as before, and ld
linked by itself is the same ld."""
import os
import re
import subprocess

import pytest

import aout
import tc
from test_cc import HELLO, OTHER, System

pytestmark = pytest.mark.system


@pytest.fixture(scope="module")
def builds(seedtools, newld, tmp_path_factory):
    """{name: (program linked by the seed ld, the same objects linked by the new one)}"""
    out = {}
    for who, tools in (("seed", seedtools), ("new", seedtools.replace(newld=newld))):
        d = str(tmp_path_factory.mktemp("link-" + who))
        made = {"c0": tc.build_c0(seedtools.replace(newld=tools.newld), d), "c1": tc.build_c1(tools, d),
                "c2": tc.build_c2(tools, d), "cpp": tc.build_cpp(tools, d), "cc": tc.build_cc(tools, d),
                "ld": tc.build_ld(tools, d)}
        for name, path in made.items():
            out.setdefault(name, []).append(path)
    return out


@pytest.mark.parametrize("name", ["c0", "c1", "c2", "cpp", "cc", "ld"])
def test_the_image_is_that_of_the_seed_ld(builds, name):
    """only two things differ: the format of the symbols (in which the seed ld cuts the names of archive members to 8
    characters), and the text of separate I and D, which the seed ld rounds to 256 bytes and ld of 2.11BSD not at all
    for the Z8001 (doc/object_format.md, "Alignment")"""
    with open(builds[name][0], "rb") as f:
        a = aout.read(f.read(), seed=True)
    with open(builds[name][1], "rb") as f:
        b = aout.read(f.read())
    assert aout.check(builds[name][1]) == []
    assert (a.magic, a.bss, a.entry, a.flag) == (b.magic, b.bss, b.entry, b.flag) and a.magic == aout.A_MAGIC3
    assert a.data == b.data
    assert len(a.text) == (len(b.text) + 255) // 256 * 256 and a.text == b.text + bytes(len(a.text) - len(b.text))
    assert [(s.name, s.type, s.value) for s in a.symbols] == [(s.name[:8], s.type, s.value) for s in b.symbols]


@pytest.mark.parametrize("separate", [False, True])
def test_a_small_program(seedtools, newld, tmp_path, separate):
    (tmp_path / "h.c").write_text('#include <stdio.h>\nint g, a[10] = { 1, 2 }; char *p = "xyz";\n'
                                  'main(){ long l = 100000L; g = 5; printf("%d %ld %d %s\\n", a[1], l / 7, g, p); return 0; }\n')
    r = tc.compile(str(tmp_path / "h.c"), str(tmp_path), seedtools)
    images = []
    for name, tools in (("s", seedtools), ("n", seedtools.replace(newld=newld))):
        out = str(tmp_path / name)
        tc.link([r.path], out, tools, separate=separate)
        assert tc.run_guest(out, [], str(tmp_path)) == (0, "2 14285 5 xyz\n")
        with open(out, "rb") as f:
            images.append(aout.read(f.read(), seed=name == "s"))
    a, b = images
    assert a.data == b.data and a.text.startswith(b.text) and not any(a.text[len(b.text):])
    if not separate:
        assert a.text == b.text


def test_passes_work_as_before(c1tools, builds, tmp_path):
    """cpp, c0, c1 and c2 linked by the new ld give the output of those linked by the seed ld"""
    source = os.path.join(tc.CPPDIR, "token.c")
    outputs = []
    for k, who in enumerate(("seed", "new")):
        tools = c1tools.replace(cpp=builds["cpp"][k], c0=builds["c0"][k], c1=builds["c1"][k], c2=builds["c2"][k])
        options = dict(defines=tc.CPP_DEFINES, includes=[tc.CPPDIR] + tc.cpp_includes(tools), cache=None, opt=True)
        r = tc.compile(source, str(tmp_path / who), tools, stop="s", **options)
        with open(r.path, "rb") as f:
            outputs.append(f.read())
    assert len(outputs[0]) > 5000 and outputs[0] == outputs[1]


def test_cc_works_as_before(seedtools, builds, tmp_path):
    tools = seedtools.replace(cpp=builds["cpp"][1], c0=builds["c0"][1], c1=builds["c1"][1], c2=builds["c2"][1])
    s = System(tmp_path, tools, builds["cc"][1])
    s.write("h.c", HELLO)
    s.write("g.c", OTHER)
    status, output = s.run("-O", "-i", "-o", "p", "h.c", "g.c")
    assert status == 0, output
    assert s.run(program=str(s.root / "w" / "p")) == (0, "v 14286\n")


def test_ld_linked_by_itself_is_the_same(seedtools, builds, tmp_path):
    ld1 = builds["ld"][1]
    ld2 = tc.build_ld(seedtools.replace(newld=ld1), str(tmp_path / "2"), cache=None)
    with open(ld1, "rb") as f, open(ld2, "rb") as g:
        assert f.read() == g.read()


def test_the_converted_libraries_and_new_toolset(c1tools):
    tools = tc.Toolset.stage1(newld=True)
    assert os.path.basename(tools.newld) == "ld" and tools.ld == c1tools.ld


def test_no_two_names_are_equal_to_as_and_ld(c1tools, tmp_path):
    """the seed as, which assembles the first as and ld, keeps 8 characters: every tool is linked without two names
    becoming one"""
    for name, modules in [(n, m) for n, (m, _) in tc.TOOLS.items()] + [("nlist", tc.NLIST_MODULES)]:
        results = tc.build_modules(name, modules, c1tools, str(tmp_path), stop="c0")
        assert tc.name_collisions([r.path for r in results]) == [], name


def test_memory_of_ld_with_2000_symbols(newld, tmp_path):
    """data, BSS and heap of ld; the rest of the 64 KB of data is for the stack"""
    from test_ld import many
    files, _ = many(2000)
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    trace = tmp_path / "trace"
    subprocess.run([tc.m8krun.program(), "-m", "/w=" + str(tmp_path), "--trace=" + str(trace), "--", newld] + sorted(files),
                   cwd=tmp_path, check=True, capture_output=True, timeout=600)
    peak = max(int(m, 16) for m in re.findall(r" break\(([0-9a-f]+),", trace.read_text()))
    print("end of the data space of ld:", peak)
    assert sum(tc.sizes(newld)[1:]) < peak < 65536 - 8192
