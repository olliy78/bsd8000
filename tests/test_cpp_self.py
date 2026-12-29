"""cpp builds itself; its text of the kernel is that of the host's cpp; how much memory it needs (plan M1.0)."""
import concurrent.futures
import difflib
import os
import re
import subprocess

import pytest

import cpputil
import kprobe
import tc

pytestmark = pytest.mark.system
OWN = ("cpp.c", "cpc.c", "token.c")


def parallel(function, items):
    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        return list(pool.map(function, items))


def difference(a, b):
    """-> "" or the first places where two token lists differ"""
    if a == b:
        return ""
    codes = difflib.SequenceMatcher(None, a, b, False).get_opcodes()
    return [(a[i:j][:5], b[k:n][:5]) for op, i, j, k, n in codes if op != "equal"][:3]


@pytest.fixture(scope="module")
def tools(c1tools):
    return c1tools.replace(include=tc.include_tree())


@pytest.fixture(scope="module")
def builds(c1tools, tmp_path_factory):
    """cpp0 (from the text of the host's cpp), cpp (from the text of cpp0), cpp2 (from the text of cpp)"""
    d = tmp_path_factory.mktemp("cpp")
    first = tc.build_cpp(c1tools, str(d / "a"))
    return (os.path.join(os.path.dirname(first), "cpp0"), first,
            tc.build_cpp(c1tools, str(d / "b"), boot=first))


def own_sources(cpp, tools, where):
    """the preprocessed text of every module of cpp, as cpp itself sees the sources"""
    out = []
    for name in tc.CPP_MODULES:
        source = os.path.join(tc.env.ROOT, "usr", "src", name)
        r = tc.compile(source, os.path.join(where, os.path.dirname(name)), tools.replace(cpp=cpp, include=tc.Seed().directory()
                       + "/include"), stop="i", defines=tc.CPP_DEFINES, includes=[tc.CPPDIR] + tc.cpp_includes(tools))
        out.append(tc._read(r.path))
    return out


def corpus(cpp, tools, where):
    def one(name):
        path = os.path.join(where, name.replace("/", "_")[:-2] + ".i")
        return cpputil.our_kernel(tools.replace(cpp=cpp), name, path, False)

    return parallel(one, kprobe.sources())


def test_cpp_is_a_fixed_point(builds, c1tools, tmp_path):
    cpp0, cpp1, cpp2 = builds
    seed = c1tools.replace(include=tc.Seed().directory() + "/include")
    texts = [own_sources(p, seed, str(tmp_path / str(i))) for i, p in enumerate(builds)]
    assert texts[0] == texts[1] == texts[2]
    out = [corpus(p, c1tools.replace(include=tc.include_tree()), str(tmp_path / ("k%d" % i))) for i, p in enumerate(builds)]
    assert len(out[0]) > 50 and out[0] == out[1] == out[2]
    assert tc._read(cpp1) == tc._read(cpp2)
    text, data, bss = tc.sizes(cpp1)
    assert text < 40000 and data + bss < 8192


def test_own_sources_give_the_tokens_of_the_host(c1tools, tmp_path):
    seed_include = tc.Seed().directory() + "/include"
    tools = c1tools.replace(include=seed_include)
    ours = own_sources(c1tools.cpp, tools, str(tmp_path / "us"))
    for name, text in zip(tc.CPP_MODULES, ours):
        source = os.path.join(tc.env.ROOT, "usr", "src", name)
        i = tc.host_preprocess(os.path.basename(name), str(tmp_path / "host.i"), tc.CPP_DEFINES,
                               [tc.CPPDIR] + tc.cpp_includes(tools), os.path.dirname(source))
        assert difference(cpputil.tokens(tc._read(i)), cpputil.tokens(text)) == "", name


@pytest.mark.parametrize("traditional", [True, False], ids=["traditional", "ansi"])
def test_kernel_gives_the_tokens_of_the_host(tools, tmp_path, traditional):
    """-t against cc -E -traditional-cpp, the default (what cc uses) against cc -E -std=c99: no difference at all"""
    include = tc.include_tree()

    def one(name):
        path = str(tmp_path / (name.replace("/", "_")[:-2] + ".i"))
        a = cpputil.tokens(cpputil.host_kernel(name, include, traditional))
        b = cpputil.tokens(cpputil.our_kernel(tools, name, path, traditional))
        return len(a), (name, difference(a, b)) if a != b else None

    results = parallel(one, kprobe.sources())
    assert sum(n for n, _ in results) > 100000      # some files are empty in this configuration
    assert [r for _, r in results if r] == []


def test_kernel_objects_are_those_of_the_host_cpp(tools, tmp_path):
    include = tc.include_tree()

    def one(name):
        stem = name.replace("/", "_")[:-2]
        objects = []
        for who, text in (("host", cpputil.host_kernel(name, include, False)),
                          ("us", cpputil.our_kernel(tools, name, str(tmp_path / (stem + ".pp")), False))):
            os.makedirs(tmp_path / who, exist_ok=True)
            source = tmp_path / who / (stem + ".i")
            source.write_bytes(re.sub(rb'(?m)^(# \d+ "[^"\n]*")[ \d]*$', rb"\1", text))
            objects.append(tc._read(tc.compile(str(source), str(tmp_path / who), tools).path))
        return name if objects[0] != objects[1] else None

    assert [r for r in parallel(one, kprobe.sources()) if r] == []


def peak_break(cpp, include, name, trace, out):
    """run cpp on a kernel file -> the highest end of the data space it asked for"""
    cmd = [tc.m8krun.program(), "-m", "/w=" + kprobe.SYS, "-m", "/usr/include=" + include, "-m", "/out=" + out,
           "--trace=" + trace, "--", cpp]
    cmd += ["-D" + d for d in kprobe.DEFINES] + ["-I.", "-I../h", "../" + name, "/out/out.i"]
    subprocess.run(cmd, cwd=kprobe.CONFIG, check=True, capture_output=True, timeout=tc.TIMEOUT)
    with open(trace) as f:
        return max(int(m, 16) for m in re.findall(r" break\(([0-9a-f]+),", f.read()))


def test_memory_that_is_left(tools, tmp_path):
    """data, BSS and heap for the largest inputs of the kernel; the rest of 64 KB is for the stack and larger inputs"""
    include = tc.include_tree()

    def one(name):
        d = tmp_path / name.replace("/", "_")
        os.makedirs(d)
        return peak_break(tools.cpp, include, name, str(d / "trace"), str(d))

    peaks = dict(zip(kprobe.sources(), parallel(one, kprobe.sources())))
    print({n: peaks[n] for n in ("sys/kern_exec.c", "sys/tty.c")}, "largest", max(peaks.items(), key=lambda p: p[1]))
    assert max(peaks.values()) < 65536 - 12288


def intermediates(tools, where, edits=None):
    """the intermediate files of the modules of cpp"""
    return [tc.compile(os.path.join(tc.env.ROOT, "usr", "src", name), os.path.join(where, os.path.dirname(name)), tools,
                       stop="c0", edits=edits, defines=tc.CPP_DEFINES,
                       includes=[tc.CPPDIR] + tc.cpp_includes(tools)).path for name in tc.CPP_MODULES]


def test_no_two_names_are_equal_to_as_and_ld(c1tools, tmp_path):
    """they keep 8 characters until M1.1, and ld joins a variable and a function of one name without a message"""
    tools = c1tools.replace(include=tc.Seed().directory() + "/include")
    assert tc.name_collisions(intermediates(tools, str(tmp_path / "a"))) == []
    without = {"cpp.h": [("#define\twarnings\tnwarnings", "")]}
    assert tc.name_collisions(intermediates(tools, str(tmp_path / "b"), without)) == [("_warning", ["_warning", "_warnings"])]
