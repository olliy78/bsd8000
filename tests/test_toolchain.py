"""The self-built tool chain (plan M1.4, doc/toolchain.md): stage 2 and 3 are a fixpoint, the build is reproducible, the
stage 2 tools do what the stage 1 tools do, and cc and make run in the guest."""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types

import pytest

import aout
import env
import kprobe
import libccmd
import tc
from test_c0_corpus import EXPECTED, TEST

pytestmark = pytest.mark.system
ACCEPTED = sorted(n for n, message in EXPECTED.items() if message is None and n != "tpr.c")
TOOLS = [n for n in tc.LAYOUT if n not in tc.LIBRARIES]
HELLO = ('#include <stdio.h>\n#define A_RATHER_LONG_FORMAT "v %ld %g\\n"\nlong g();\n'
         'main(){ long a = 100000L; printf(A_RATHER_LONG_FORMAT, g(a) / 7, 1.5 / 7); return 0; }\n')
OTHER = "long g(x) long x; { return x + 1; }\n"


def read(path):
    with open(path, "rb") as f:
        return f.read()


def pool_map(function, items):
    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        return list(pool.map(function, items))


@pytest.fixture(scope="module")
def chain(c1tools, tmp_path_factory):
    """the three stages (through the cache)"""
    return tc.build_toolchain(str(tmp_path_factory.mktemp("chain")))


@pytest.fixture(scope="module")
def first(c1tools):
    """stage 1 with the headers of this tree, as stage 2 is compiled with"""
    return c1tools.replace(include=tc.include_tree())


@pytest.fixture(scope="module")
def second(chain):
    return chain.tools


@pytest.fixture(scope="module")
def root(chain, tmp_path_factory):
    """the installed tool chain: a root directory of the guest"""
    d = str(tmp_path_factory.mktemp("root"))
    tc.install(chain, d)
    return d


# ---- the fixpoint

@pytest.mark.parametrize("name", list(tc.LAYOUT))
def test_stage_2_equals_stage_3(chain, name):
    assert read(chain.stage2[name]) == read(chain.stage3[name]), name


def test_the_stages_are_complete_and_free_of_the_seed(chain, c1tools):
    assert chain.differences == [] and sorted(chain.stage2) == sorted(tc.LAYOUT)
    for name in TOOLS:
        o = aout.read(read(chain.stage2[name]))
        symbols = {s.name for s in o.symbols}
        # separate I and D; nothing of the compat modules of the seed libc (SEED_FS, _doprnt of V7)
        assert o.magic == aout.A_MAGIC3, name
        assert not symbols & {"_z_open", "__doprnt", "_mkstemp_seed"}, name
    # the stage 2 compiler is not the stage 1 compiler: it is linked with another libc
    assert read(chain.stage2["c1"]) != read(c1tools.c1)


def test_the_command(chain, tmp_path):
    """./mk toolchain: exit status 0, the layout, the summary with sizes and sha256 of what was installed"""
    out = tmp_path / "tc"
    r = subprocess.run([os.path.join(env.ROOT, "mk"), "toolchain", "-o", str(out), "-j", "4"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert r.stdout == (out / "toolchain.txt").read_text() and r.stdout.startswith("stage 2 == stage 3: yes\n")
    for name, where in tc.LAYOUT.items():
        data = read(out / where)
        assert data == read(chain.stage2[name]), where
        assert re.search(r"(?m)^%s .* %d  %s$" % (re.escape(where), len(data), tc._sha(data)), r.stdout), where
    assert (out / "usr" / "include" / "stdio.h").is_file() and (out / "tmp").is_dir()


def size_edit(text):
    """an edit of size.c that changes its data"""
    return {"size": {"bin/size.c": [("main(argc, argv)", 'char marker[] = "%s";\n\nmain(argc, argv)' % text)]}}


def test_counter_a_difference_between_the_stages(chain, tmp_path):
    """another size.c in stage 3: exactly size differs, the command fails and installs nothing"""
    status, text = tc.toolchain(str(tmp_path / "bad"), edits={3: size_edit("stage3")})
    assert status == 1 and text.startswith("stage 2 == stage 3: NO, differ: size\n"), text
    assert not (tmp_path / "bad" / "bin").exists() and (tmp_path / "bad" / "toolchain.txt").read_text() == text


# ---- reproducible

LONG_NAME = "/a_directory_of_the_host" * 7 + "/file.c"       # 175 characters


def test_c0_and_a_long_file_name(first, second, tmp_path):
    """c0 of PL500 writes past the 64 characters of its file name buffer and dies with SIGSEGV; a tree at a long path
    gave such names to the bootstrap of cpp"""
    source = tmp_path / "long.i"
    for name, shown in ((LONG_NAME, LONG_NAME), ("/x" * 200 + "/file.c", ("/x" * 200)[:255])):
        source.write_text('# 1 "%s"\nint x;\nf() { x = ; }\n' % name)
        for k, tools in enumerate((first, second)):
            with pytest.raises(tc.ToolError) as e:
                tc.compile(str(source), str(tmp_path / str(k)), tools, stop="c0")
            assert e.value.status == 1 and "%s:2: Expression syntax" % shown in e.value.output, (e.value.status,
                                                                                                e.value.output)


def test_counter_c0_of_pl500_and_a_long_file_name(c1tools, tmp_path):
    """the c0 without the limit, as PL500 has it: SIGSEGV, not a message"""
    bad = tc.build_c0(c1tools, str(tmp_path / "c0"),
                      edits={"c00.c": [("if (sp < filename + sizeof(filename) - 1)", "")],
                             "c0.h": [("char\tfilename[256];", "char\tfilename[64];")]})
    source = tmp_path / "long.i"
    source.write_text('# 1 "%s"\nint x;\nf() { x = ; }\n' % LONG_NAME)
    with pytest.raises(tc.ToolError) as e:
        tc.compile(str(source), str(tmp_path / "o"), c1tools.replace(c0=bad), stop="c0")
    assert e.value.status == 139, (e.value.status, e.value.output)


def test_the_bootstrap_cpp_gets_no_host_path(tmp_path):
    source = os.path.join(tc.CPPDIR, "token.c")
    out = tc.host_preprocess("token.c", str(tmp_path / "token.i"), tc.CPP_DEFINES, [tc.CPPDIR, tc.INCLUDE], tc.CPPDIR)
    assert os.path.isfile(source) and env.ROOT.encode() not in read(out) and b'# ' in read(out)

def installed(directory):
    """{path below `directory`: contents} of an installed tool chain, without the build directory"""
    return tc._tree(directory, lambda n: not n.startswith("build" + os.sep))


def assert_identical(a, b):
    first_, second_ = installed(a), installed(b)
    assert sorted(first_) == sorted(second_)
    assert [n for n in first_ if first_[n] != second_[n]] == []


def assert_no_paths(directory, paths):
    """no installed file holds one of the host paths"""
    found = [(n, p) for n, d in installed(directory).items() if not n.startswith("usr" + os.sep)
             for p in paths if p.encode() in d]
    assert found == [], found


def test_two_builds_without_cache_are_identical(tmp_path):
    """SLOW (about 25 minutes): the whole chain twice without the cache, once from this tree and once from a copy of it
    at another path; the installed files are identical and hold no path of the host."""
    copy = tmp_path / "another" / "place" / "of-the-tree"
    ignore = shutil.ignore_patterns("__pycache__", "work")
    shutil.copytree(os.path.join(env.ROOT, "tools"), copy / "tools", ignore=ignore)
    for part in ("include", "src/lib", "src/bin", "src/usr.bin", "src/usr.lib", "src/sys"):
        shutil.copytree(os.path.join(env.ROOT, "usr", part), copy / "usr" / part, symlinks=True)
    os.symlink(os.readlink(os.path.join(env.ROOT, "sys")), copy / "sys")      # usr/include links through it
    assert (copy / "usr" / "include" / "sys" / "errno.h").is_file()
    cache = tmp_path / "cache"
    environment = dict(os.environ, K1520EMU=env.emulator(), BSD8000_SEED_DISK=env.seed_disk(), BSD8000_CACHE=str(cache))
    builds = [(env.ROOT, tmp_path / "a"), (str(copy), tmp_path / "b")]

    def build(item):
        source, out = item
        temporary = str(out) + ".tmp"
        os.makedirs(temporary)
        return subprocess.run([sys.executable, "-I", os.path.join(source, "tools", "tc.py"), "toolchain", "--no-cache",
                               "-j", "2", "-o", str(out)], capture_output=True, text=True,
                              env=dict(environment, TMPDIR=temporary), timeout=3600)

    results = pool_map(build, builds)
    for r in results:
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert results[0].stdout == results[1].stdout
    assert_identical(str(tmp_path / "a"), str(tmp_path / "b"))
    for _, out in builds:
        assert_no_paths(str(out), [str(tmp_path), env.ROOT, os.path.expanduser("~")])
    assert not cache.exists(), "--no-cache wrote into the cache"
    # the members of the library carry no date, owner or group of the host (the table of contents: the fixed date)
    for m in aout.read_archive(read(tmp_path / "a" / "lib" / "libc.a")):
        assert (m.date, m.uid, m.gid, m.mode) == (0x7fffffff if m.name == aout.SYMDEF else 0, 0, 0, 0o100644), m.name


def test_counter_time_stamp_in_an_archive(chain, tmp_path, monkeypatch):
    """a table of contents dated with the clock of the host: the comparison of two builds names libc.a"""
    tc.install(chain, str(tmp_path / "a"))
    real = aout.toc
    monkeypatch.setattr(aout, "toc", lambda members: real(members, date=int(time.time())))
    lib = tc.build_libc(chain.tools, str(tmp_path / "libc"))
    broken = dict(chain.stage2, **{"libc.a": lib.libc})
    tc.install(tc.Toolchain(broken, {}, [], chain.tools), str(tmp_path / "b"))
    with pytest.raises(AssertionError, match=r"\['lib/libc.a'\]"):
        assert_identical(str(tmp_path / "a"), str(tmp_path / "b"))


def test_counter_host_path_in_an_output(chain, first, tmp_path):
    """a program that holds the directory it was built in: the search for host paths names it"""
    libc = tc.Libc(chain.tools.crt0, chain.tools.libc, [])
    path = tc.build_native("size", first, libc, str(tmp_path / "s"), size_edit(str(tmp_path))["size"])
    tc.install(tc.Toolchain(dict(chain.stage2, size=path), {}, [], chain.tools), str(tmp_path / "out"))
    with pytest.raises(AssertionError, match=r"bin/size"):
        assert_no_paths(str(tmp_path / "out"), [str(tmp_path)])


# ---- stage 2 does what stage 1 does

CASES = {
    "syntax.c": "int x;\nf() { x = ; y }\n",
    "undeclared.c": "f() { return nothing + 1; }\ng() { struct s { int a; } v; v.b = 1; }\n",
    "nothere.c": '#include "nothere.h"\nint x;\n',
    "open.c": "#if 1\nint x;\n",
    "warn.c": '#define A 1\n#define A 2\nint x = A;\nf() { char c; c = 1000; return c; }\n',
    "float.c": "double a = 0.1, b = 1.0e30, c = 3.14159265358979323846, d = 1.7e38, e = 2.5e-38, f1 = 123456789012345.678;\n"
               "float g = 0.1;\nf() { return a * 1.1 + b / 3.0e5 > 0.000001; }\n",
}


def hex_case(text):
    """assembler text with the hexadecimal constants in capitals: "%x" of c1 is written in capitals by the printf of the
    MUTOS libc and in small letters by that of 2.11BSD.  as and c2 read both, and the objects are compared unchanged."""
    return re.sub(rb"%[0-9a-f]+", lambda m: m.group(0).upper(), text)


def passes(tools, source, directory, keywords):
    """the output and messages of every pass, or the failure -> [(stop, result)]"""
    out = []
    for stop, opt in (("i", False), ("c0", False), ("s", False), ("s", True), ("o", True)):
        where = os.path.join(directory, stop + str(int(opt)))
        try:
            r = tc.compile(source, where, tools, stop=stop, opt=opt, **keywords)
        except tc.ToolError as e:
            out.append((stop, opt, "error", e.passname, e.status, e.output))
            continue
        files = [read(r.path)] + ([read(r.strings)] if r.strings else [])
        if stop == "s":
            files = [hex_case(f) for f in files]
        out.append((stop, opt, "ok", r.messages, files))
    return out


def differing(a, b, sources, directory):
    """-> the names of the sources for which the two Toolsets do not give the same"""
    def one(item):
        number, (source, keywords) = item
        results = [passes(t, source, os.path.join(directory, who, str(number)), keywords) for who, t in (("1", a), ("2", b))]
        if results[0] != results[1]:
            return os.path.basename(source), [(x[:4], y[:4]) for x, y in zip(*results) if x != y]

    return [d for d in pool_map(one, enumerate(sources)) if d]


def test_the_compiler_passes(first, second, tmp_path):
    """the test programs of ccom and the error cases: cpp, c0, c1, c2 and as, messages included"""
    for name, text in CASES.items():
        (tmp_path / name).write_text(text)
    sources = [(os.path.join(TEST, n), {"includes": [tc.CCOM]}) for n in ACCEPTED]
    sources += [(str(tmp_path / n), {}) for n in CASES]
    sources += [(os.path.join(TEST, n), {"includes": [tc.CCOM]}) for n, m in sorted(EXPECTED.items()) if m is not None]
    assert differing(first, second, sources, str(tmp_path / "o")) == []
    # the cases are what they claim to be
    failed = {r[3] for n in ("syntax.c", "undeclared.c", "nothere.c", "open.c")
              for r in passes(second, str(tmp_path / n), str(tmp_path / "check"), {}) if r[2] == "error"}
    assert failed == {"cpp", "c0"}


def test_the_kernel(first, second, tmp_path):
    """every file of the kernel, preprocessed by the two cpp with the same options"""
    def one(name):
        stem = name.replace("/", "_")[:-2] + ".i"
        texts = [read(kprobe.preprocess(name, str(tmp_path / who / stem), t)) for who, t in (("1", first), ("2", second))]
        return name if texts[0] != texts[1] else None

    names = kprobe.sources()
    assert len(names) >= 68 and [n for n in pool_map(one, names) if n] == []
    sources = [(str(tmp_path / "1" / (n.replace("/", "_")[:-2] + ".i")), {}) for n in names]
    assert differing(first, second, sources, str(tmp_path / "o")) == []


def test_counter_a_compiler_that_differs(chain, first, second, tmp_path):
    """a stage 2 c2 without one of its rules: the comparison names the files the rule changes"""
    libc = tc.Libc(chain.tools.crt0, chain.tools.libc, [])
    bad = tc.build_native("c2", first, libc, str(tmp_path / "c2"),
                          {"lib/c2/c20.c": [("\t\t\tcomjump();\n\t\t\trmove();", "\t\t\tcomjump();")]})
    sources = [(os.path.join(TEST, n), {"includes": [tc.CCOM]}) for n in ACCEPTED]
    names = differing(first, second.replace(c2=bad), sources, str(tmp_path / "o"))
    assert names and all(all(x[:2] == ("s", True) or x[:2] == ("o", True) for x, _ in d) for _, d in names), names


# ---- the object file tools

SOURCES = {
    "a.c": "int shared_variable_with_a_long_name_1;\nint table[100] = { 1, 2 };\n"
           "f() { return g(shared_variable_with_a_long_name_2) + table[1]; }\n",
    "b.c": "int shared_variable_with_a_long_name_2 = 5;\nstatic int s;\nchar buffer[1000];\n"
           "g(x) { s += x; return s + buffer[0]; }\n",
    "m.c": "main() { return f(); }\n",
    "twice.c": "g() {}\n",
}


@pytest.fixture(scope="module")
def inputs(first, objtools, tmp_path_factory):
    """files the tool cases start from"""
    d = tmp_path_factory.mktemp("inputs")
    for name, text in SOURCES.items():
        (d / name).write_text(text)
        tc.compile(str(d / name), str(d), first, opt=True)
    (d / "good.s").write_bytes(read(tc.compile(str(d / "a.c"), str(d), first, stop="s").path))
    (d / "bad.s").write_text("junk r99,\n\tld r1,nowhere(r99)\n")
    (d / "text").write_text("this is no object file\n")
    (d / "crt0.o").write_bytes(read(first.crt0))        # replaced below by that of the new libc
    return d


CASE_LIST = [
    ("ld", "-X", "-o", "a.out", "crt0.o", "m.o", "a.o", "b.o", "libc.a"),
    ("ld", "-X", "-i", "-s", "-o", "a.out", "crt0.o", "m.o", "a.o", "b.o", "libc.a"),
    ("ld", "-r", "-o", "a.out", "a.o", "b.o"),
    ("ld", "-X", "-o", "a.out", "crt0.o", "m.o", "libc.a"),
    ("ld", "-X", "-o", "a.out", "crt0.o", "m.o", "a.o", "b.o", "twice.o", "libc.a"),
    ("ld", "-o", "a.out", "missing.o"),
    ("ld", "-o", "a.out", "text"),
    ("ld", "-Q"),
    ("as", "-u", "-o", "a.out", "good.s"),
    ("as", "-u", "-o", "a.out", "bad.s"),
    ("as", "-u", "-o", "a.out", "missing.s"),
    ("nm", "a.o"), ("nm", "-n", "a.o", "b.o"), ("nm", "-g", "-r", "b.o"), ("nm", "-u", "a.o"), ("nm", "-o", "b.o", "l.a"),
    ("nm", "-p", "l.a"), ("nm", "text"), ("nm", "missing.o"), ("nm", "p"),
    ("size", "a.o", "b.o", "p"), ("size", "text"), ("size", "missing.o"),
    ("strip", "p"), ("strip", "a.o"), ("strip", "text"), ("strip", "missing.o"),
    ("ar", "rv", "new.a", "a.o", "b.o"), ("ar", "cq", "new.a", "a.o", "b.o"), ("ar", "t", "l.a"), ("ar", "tv", "l.a"),
    ("ar", "xv", "l.a", "b.o"), ("ar", "p", "l.a", "a.o"), ("ar", "dv", "l.a", "a.o"), ("ar", "mv", "l.a", "a.o"),
    ("ar", "rv", "l.a", "text"), ("ar", "ru", "l.a", "a.o"), ("ar", "t", "l.a", "missing.o"), ("ar", "t", "missing.a"),
    ("ar", "t", "text"), ("ar", "q", "l.a", "missing.o"), ("ar", "z", "l.a"), ("ar",),
    ("ranlib", "l.a"), ("ranlib", "text"), ("ranlib", "missing.a"), ("ranlib",),
]


def normalized(data):
    """an archive as a list of members without the times and owners of the run"""
    if not data.startswith(aout.ARMAG):
        return data
    return [(m.name, m.data, m.mode) for m in aout.read_archive(data)]


def upper_hex(output):
    """size prints its hex column with "%lx": capitals by the printf of the MUTOS libc, small letters by that of 2.11BSD
    (as on the PDP-11)"""
    return re.sub(rb"(?m)^(\d+\t\d+\t\d+\t\d+\t)([0-9a-f]+)", lambda m: m.group(1) + m.group(2).upper(), output)


def tool_run(programs, abi, inputs, directory, case, etc):
    """one case in a fresh copy of the inputs -> (status, output, {file: contents})"""
    shutil.copytree(inputs, directory)
    for n in os.listdir(directory):
        os.utime(os.path.join(directory, n), (500000000, 500000000))
    bin_ = directory + ".bin"
    os.makedirs(bin_)
    shutil.copy(programs[case[0]], os.path.join(bin_, case[0]))
    cmd = [tc.m8krun.program(), "--abi", abi, "--time", "500000000", "-m", "/w=" + directory, "-m", "/bin=" + bin_,
           "-m", "/etc=" + etc, "--", "/bin/" + case[0]] + list(case[1:])
    r = subprocess.run(cmd, cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=300)
    files = {n: normalized(read(os.path.join(directory, n))) for n in sorted(os.listdir(directory))}
    output = upper_hex(r.stdout) if case[0] == "size" else r.stdout
    return r.returncode, output, files


def tool_differences(one, two, inputs, directory, etc, cases=CASE_LIST):
    """(programs, abi) twice -> [(case, what differs)]"""
    def compare(item):
        number, case = item
        a, b = [tool_run(programs, abi, str(inputs), os.path.join(directory, who + str(number)), case, etc)
                for who, (programs, abi) in (("x", one), ("y", two))]
        if a != b:
            names = sorted(n for n in set(a[2]) | set(b[2]) if a[2].get(n) != b[2].get(n))
            return " ".join(case), (a[0], a[1]), (b[0], b[1]), names

    return [d for d in pool_map(compare, enumerate(cases)) if d]


@pytest.fixture(scope="module")
def tool_inputs(inputs, chain, first, second, objtools, tmp_path_factory):
    """the inputs, with the libc, a program and an archive of this tree"""
    d = str(tmp_path_factory.mktemp("tool-inputs") / "i")
    shutil.copytree(inputs, d)
    shutil.copy(second.crt0, os.path.join(d, "crt0.o"))
    shutil.copy(second.libc, os.path.join(d, "libc.a"))
    tc.link([os.path.join(d, n) for n in ("m.o", "a.o", "b.o")], os.path.join(d, "p"), second)
    members = [aout.Member(n, read(os.path.join(d, n))) for n in ("a.o", "b.o")]
    with open(os.path.join(d, "l.a"), "wb") as f:
        f.write(aout.write_archive(members, ranlib=True))
    return d


def stage1_programs(first, objtools):
    return dict(objtools, ld=first.newld, **{"as": first.as_})


def test_the_object_file_tools(chain, first, objtools, tool_inputs, tmp_path):
    """as, ld, nm, ar, ranlib, size and strip of stage 1 and 2: same status, same output, same files"""
    found = tool_differences((stage1_programs(first, objtools), "mutos"), (chain.stage2, "bsd"), tool_inputs,
                             str(tmp_path), os.path.dirname(chain.stage2["syserrlst"]))
    assert found == [], "\n".join(map(repr, found))


def test_counter_a_tool_that_differs(chain, first, objtools, tool_inputs, tmp_path):
    """a stage 2 size that prints another heading is found by exactly the case that prints it"""
    libc = tc.Libc(chain.tools.crt0, chain.tools.libc, [])
    bad = tc.build_native("size", first, libc, str(tmp_path / "s"), {"bin/size.c": [("text\\tdata", "txt\\tdata")]})
    cases = [c for c in CASE_LIST if c[0] == "size"]
    found = tool_differences((stage1_programs(first, objtools), "mutos"), (dict(chain.stage2, size=bad), "bsd"),
                             tool_inputs, str(tmp_path / "run"), os.path.dirname(chain.stage2["syserrlst"]), cases)
    assert [d[0] for d in found] == ["size a.o b.o p"], found


# ---- cc and make in the guest

class Guest:
    """the installed tool chain as the root of the guest, with a working directory and a visible /tmp"""

    def __init__(self, root, directory):
        self.root = root
        self.work, self.tmp = os.path.join(directory, "w"), os.path.join(directory, "tmp")
        os.makedirs(self.work)
        os.makedirs(self.tmp)

    def run(self, program, *args, timeout=600):
        cmd = [tc.m8krun.program(), "--abi", "bsd", "-r", self.root, "-m", "/w=" + self.work, "-m", "/tmp=" + self.tmp,
               "--", program] + list(args)
        r = subprocess.run(cmd, cwd=self.work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout)
        return r.returncode, r.stdout.decode("latin-1")

    def ok(self, program, *args):
        status, out = self.run(program, *args)
        assert status == 0, (program, args, status, out[-3000:])
        return out

    def write(self, **files):
        for name, text in files.items():
            with open(os.path.join(self.work, name.replace("_", ".")), "w") as f:
                f.write(text)

    def files(self):
        return sorted(os.listdir(self.work))

    def read(self, name):
        return read(os.path.join(self.work, name))

    def clean(self):
        assert os.listdir(self.tmp) == [], "temporary files left: %s" % os.listdir(self.tmp)


@pytest.fixture
def guest(root, tmp_path):
    g = Guest(root, str(tmp_path / "guest"))
    g.write(h_c=HELLO, g_c=OTHER)
    return g


RESULT = "v 14285 0.214286\n"


def test_cc_compiles_links_and_runs(guest):
    out = guest.ok("/bin/cc", "-d", "-O", "-o", "hello", "h.c", "g.c")
    assert [s.split(":")[0] for s in out.splitlines() if s.startswith("/")] == \
        ["/lib/cpp", "/lib/c0", "/lib/c1", "/lib/c2", "/bin/as"] * 2 + ["/bin/ld"], out
    assert guest.ok("/w/hello") == RESULT
    assert guest.files() == ["g.c", "g.o", "h.c", "h.o", "hello"]
    guest.clean()


def test_cc_stops(guest):
    guest.ok("/bin/cc", "-c", "h.c")
    assert guest.files() == ["g.c", "h.c", "h.o"]
    guest.ok("/bin/cc", "-S", "g.c")
    plain = guest.read("g.s")
    guest.ok("/bin/cc", "-O", "-S", "g.c")
    assert b"g:" in plain and len(guest.read("g.s")) < len(plain)
    out = guest.ok("/bin/cc", "-E", "g.c")
    assert "long g(x) long x; { return x + 1; }" in out
    guest.ok("/bin/cc", "-c", "g.s")            # assembler input
    guest.ok("/bin/cc", "-o", "p", "h.o", "g.o")
    assert guest.ok("/w/p") == RESULT and aout.read(guest.read("p")).magic == aout.A_MAGIC1
    guest.ok("/bin/cc", "-i", "-o", "q", "h.o", "g.o")
    assert guest.ok("/w/q") == RESULT and aout.read(guest.read("q")).magic == aout.A_MAGIC3
    guest.clean()


def test_cc_is_the_driver_of_the_host(guest, second, tmp_path):
    """cc in the guest and tc.compile with the same passes give the same assembler text"""
    guest.ok("/bin/cc", "-O", "-S", "g.c")
    host = tc.compile(os.path.join(guest.work, "g.c"), str(tmp_path / "host"), second, opt=True, stop="s")
    assert guest.read("g.s") == read(host.path)


@pytest.mark.parametrize("source, message", [("int x;\nf() { x = ; }\n", "Expression syntax"),
                                             ('#include "nothere.h"\n', "nothere.h"),
                                             ("main() { nowhere(); }\n", "nowhere")])
def test_cc_errors(guest, source, message):
    guest.write(bad_c=source)
    status, out = guest.run("/bin/cc", "-O", "-o", "p", "bad.c", "g.c")
    assert status != 0 and message in out, (status, out)
    if "nowhere" in message:        # as in PL500, ld writes its output, but not executable
        assert not os.stat(os.path.join(guest.work, "p")).st_mode & 0o111
    else:
        assert "p" not in guest.files() and "bad.o" not in guest.files(), guest.files()
    guest.clean()


def test_counter_cc_that_leaves_temporary_files(chain, first, root, tmp_path):
    """a cc without its unlink of the temporary files is found"""
    libc = tc.Libc(chain.tools.crt0, chain.tools.libc, [])
    bad = tc.build_native("cc", first, libc, str(tmp_path / "cc"),
                          {"bin/cc.c": [("#define\tcunlink(s)\tif (s) unlink(s)", "#define\tcunlink(s)\t")]})
    where = str(tmp_path / "root")
    shutil.copytree(root, where)
    shutil.copy(bad, os.path.join(where, "bin", "cc"))
    g = Guest(where, str(tmp_path / "guest"))
    g.write(g_c=OTHER)
    g.ok("/bin/cc", "-O", "-c", "g.c")
    with pytest.raises(AssertionError, match="temporary files left: .*ctm"):
        g.clean()


MAKEFILE = "hello: h.o g.o\n\tcc -O -o hello h.o g.o\nCFLAGS=-O\n"


@pytest.fixture(scope="module")
def makeroot(chain, root, tmp_path_factory):
    """the installed tool chain with make and sh of 2.11BSD, built by it"""
    d = tmp_path_factory.mktemp("make")
    commands = libccmd.Commands(d / "cmds", types.SimpleNamespace(tools=chain.tools))
    where = str(d / "root")
    shutil.copytree(root, where)
    for name in ("make", "sh"):
        shutil.copy(commands.build(name), os.path.join(where, "bin", name))
    return where


def test_make_in_the_guest(makeroot, tmp_path):
    g = Guest(makeroot, str(tmp_path / "guest"))
    g.write(h_c=HELLO, g_c=OTHER, makefile=MAKEFILE)
    out = g.ok("/bin/make")
    assert out == "cc -O -c h.c\ncc -O -c g.c\ncc -O -o hello h.o g.o\n", out
    assert g.ok("/w/hello") == RESULT
    assert "up to date" in g.ok("/bin/make")
    # the times of the files count in seconds: set the results back, then g.c between them and now
    past = time.time() - 1000
    for n in ("h.c", "g.c", "h.o", "g.o", "hello"):
        os.utime(os.path.join(g.work, n), (past,) * 2)
    os.utime(os.path.join(g.work, "g.c"), (past + 500,) * 2)
    out = g.ok("/bin/make")
    assert out == "cc -O -c g.c\ncc -O -o hello h.o g.o\n", out
    g.write(g_c="long g(x) long x; { return x + ; }\n")
    for n in ("g.o", "hello"):
        os.utime(os.path.join(g.work, n), (past,) * 2)
    status, out = g.run("/bin/make")
    assert status != 0 and "Expression syntax" in out, (status, out)
    g.clean()


# ---- limits

def highest_break(programs, name, directory, args):
    """run the stage 2 program `name` in `directory` and watch its sbrk calls -> (status, highest break of its data space)"""
    bin_ = os.path.join(os.path.dirname(directory), "limit-bin")
    os.makedirs(bin_, exist_ok=True)
    shutil.copy(programs[name], os.path.join(bin_, name))
    _, data, bss = tc.sizes(programs[name])
    top = data + bss
    cmd = [tc.m8krun.program(), "--abi", "bsd", "--trace", "-m", "/w=" + directory, "-m", "/bin=" + bin_,
           "-m", "/usr/include=" + tc.include_tree(), "--", "/bin/" + name] + list(args)
    pattern = re.compile(rb"^\d+ sbrk\(([0-9a-f]{4}),.*\) = 0, ")
    with subprocess.Popen(cmd, cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE) as p:
        for line in p.stderr:
            m = pattern.match(line)
            if m:
                top = max(top, int(m.group(1), 16))
    return p.returncode, top


def many_symbols(variables, functions):
    """C source with many external symbols of long names"""
    text = "".join("int a_global_variable_with_a_long_name_%04d;\n" % k for k in range(variables))
    return text + "".join("function_with_a_long_name_%04d(x) { return x + a_global_variable_with_a_long_name_%04d; }\n" % (k, k)
                          for k in range(functions))


@pytest.fixture(scope="module")
def large(chain, second, tmp_path_factory):
    """large inputs: the largest file of the kernel, sources of many symbols, the objects of the kernel up to 60 KB of
    text"""
    d = tmp_path_factory.mktemp("large") / "w"
    d.mkdir()
    pre = {}
    for name in kprobe.sources():
        pre[name] = kprobe.preprocess(name, str(d / "i" / (name.replace("/", "_")[:-2] + ".i")), second)
    biggest = max(pre, key=lambda n: os.path.getsize(pre[n]))
    shutil.copy(pre[biggest], d / "big.i")
    (d / "many.c").write_text(many_symbols(1200, 400))
    # c2 holds the data declarations in front of the first function and has no room for those of many.c
    (d / "some.c").write_text(many_symbols(600, 200))
    tc.compile(str(d / "some.c"), str(d), second, stop="s")
    tc.compile(str(d / "i" / "sys_kern_sig.i"), str(d), second, opt=True)
    objects, text, data, symbols = [], 0, 0, 0
    for name, path in pre.items():
        r = tc.compile(path, str(d / "o"), second, opt=True)
        t, dd, bb = tc.sizes(r.path)
        more = symbols + len(aout.read(read(r.path)).symbols)
        # one link of at most 64 KB text and data, and at most 4,096 symbols for the relocation words of "ld -r"
        if text + t > 60000 or data + dd + bb > 60000 or more > 4000:
            continue
        text, data, symbols = text + t, data + dd + bb, more
        shutil.copy(r.path, d / ("%02d.o" % len(objects)))
        objects.append("%02d.o" % len(objects))
    assert len(objects) > 20 and symbols > 3000, (len(objects), text, symbols)
    for stem in ("big", "many"):
        source = str(d / (stem + (".i" if stem == "big" else ".c")))
        tc.compile(source, str(d), second, stop="c0")
        shutil.copy(os.path.join(str(d), stem + ".t1"), d / (stem + ".1"))
        shutil.copy(os.path.join(str(d), stem + ".t2"), d / (stem + ".2"))
        shutil.copy(tc.compile(source, str(d / "s"), second, stop="s").path, d / (stem + ".s"))
    return str(d), objects, biggest


def limit_cases(objects):
    return [
        ("cpp", "cpp", ["-I.", "many.c", "out.i"]),
        ("c0", "c0 big", ["big.i", "t1", "t2"]), ("c0", "c0 many", ["many.c", "t1", "t2"]),
        ("c1", "c1 big", ["big.1", "big.2", "out.s"]), ("c1", "c1 many", ["many.1", "many.2", "out.s"]),
        ("c2", "c2 big", ["big.s", "out.s"]), ("c2", "c2 some", ["some.s", "out.s"]),
        ("as", "as big", ["-u", "-o", "out.o", "big.s"]), ("as", "as some", ["-u", "-o", "out.o", "some.s"]),
        ("ld", "ld", ["-r", "-o", "all.o"] + objects),
        ("nm", "nm", ["all.o"]), ("size", "size", objects), ("ar", "ar", ["rc", "all.a"] + objects),
        ("ranlib", "ranlib", ["all.a"]), ("strip", "strip", ["all.o"]),
    ]


def test_every_tool_on_a_large_input(chain, large, tmp_path, record_property):
    """each stage 2 tool works; what is left of its 64 KB data space above the highest break (the stack lives there too)"""
    directory, objects, biggest = large
    w = str(tmp_path / "w")
    shutil.copytree(directory, w, ignore=shutil.ignore_patterns("i", "o", "s"))
    free = {}
    for name, label, args in limit_cases(objects):     # in order: nm and strip read what ld wrote
        status, top = highest_break(chain.stage2, name, w, args)
        assert status == 0, (label, status)
        free[label] = 65536 - top
        record_property(label, free[label])
    print("largest kernel file %s; free above the break: %s" % (biggest, free))
    assert all(v >= 4096 for v in free.values()), free
    assert os.path.getsize(os.path.join(w, "all.a")) > 100000


@pytest.mark.parametrize("variables, functions, opt, passname, message", [
    (1200, 10, True, "c2", "out of space"), (900, 300, False, "as", "symbol table overflow")])
def test_the_limits_of_c2_and_as(first, second, tmp_path, variables, functions, opt, passname, message):
    """more external symbols than c2 or as can hold: the same message and status in stage 1 and 2 (their own limits,
    not those of the libc)"""
    source = tmp_path / "many.c"
    source.write_text(many_symbols(variables, functions))
    results = []
    for tools in (first, second):
        with pytest.raises(tc.ToolError) as e:
            tc.compile(str(source), str(tmp_path / str(len(results))), tools, stop="s" if opt else "o", opt=opt)
        results.append((e.value.passname, e.value.status, e.value.output))
    assert results[0] == results[1] and results[0][0] == passname and message in results[0][2], results


def test_counter_a_tool_with_less_memory(chain, first, large, tmp_path):
    """the measurement sees 20,000 bytes more of bss"""
    libc = tc.Libc(chain.tools.crt0, chain.tools.libc, [])
    bad = tc.build_native("size", first, libc, str(tmp_path / "s"),
                          {"bin/size.c": [("main(argc, argv)", "char ballast[20000];\n\nmain(argc, argv)")]})
    directory, objects, _ = large
    w = str(tmp_path / "w")
    shutil.copytree(directory, w, ignore=shutil.ignore_patterns("i", "o", "s"))
    normal = highest_break(chain.stage2, "size", w, objects)[1]
    more = highest_break(dict(chain.stage2, size=bad), "size", w, objects)[1]
    assert more - normal >= 20000, (normal, more)
