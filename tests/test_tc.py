"""Tool chain driver: seed tools, cache hits and misses, errors, parallel callers, bootstrap edits."""
import os
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest

import tc

MAIN = '#include "h.h"\nint x = VALUE;\n#ifdef EXTRA\nint y;\n#endif\n'


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "h.h").write_text("#define VALUE 1\n")
    (tmp_path / "src" / "m.c").write_text(MAIN)
    return tmp_path


def build(project, tools, cache, **kw):
    """-> (object bytes, set of the passes that missed the cache)"""
    del cache.log[:]
    r = tc.compile(str(project / "src" / "m.c"), str(project / "out"), tools, cache=cache, **kw)
    return tc._read(r.path), [p for p, hit in cache.log if not hit]


def test_cache_hit_and_miss(seed, project):
    cache = tc.Cache(str(project / "cache"))
    first, miss = build(project, seed, cache)
    assert miss == ["cpp", "c0", "c1", "as"]
    again, miss = build(project, seed, cache)
    assert again == first and miss == []
    # a header
    (project / "src" / "h.h").write_text("#define VALUE 2\n")
    header, miss = build(project, seed, cache)
    assert header != first and miss == ["cpp", "c0", "c1", "as"]
    # an option
    _, miss = build(project, seed, cache, defines=["EXTRA"])
    assert "cpp" in miss and "c0" in miss
    # optimizer on: only the new pass and what follows it
    _, miss = build(project, seed, cache, opt=True)
    assert miss[:1] == ["c2"] and "c0" not in miss
    # a pass: the same program with other bytes is another pass
    other = project / "c0copy"
    other.write_bytes(tc._read(seed.c0) + b"\0\0")
    _, miss = build(project, seed.replace(c0=str(other)), cache)
    assert miss == ["c0"]
    # the runner
    real = tc.m8krun.program()
    copy = project / "m8krun"
    shutil.copy(real, copy)
    with open(copy, "ab") as f:
        f.write(b"\0")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tc.m8krun, "program", lambda: str(copy))
        _, miss = build(project, seed, cache)
    assert miss == ["cpp", "c0", "c1", "as"]


def test_system_header_is_part_of_the_key(seed, project):
    inc = project / "inc"
    shutil.copytree(seed.include, inc)
    (inc / "sys.h").write_text("#define VALUE 1\n")
    (project / "src" / "m.c").write_text("#include <sys.h>\nint x = VALUE;\n")
    cache = tc.Cache(str(project / "cache"))
    tools = seed.replace(include=str(inc))
    first, _ = build(project, tools, cache)
    (inc / "sys.h").write_text("#define VALUE 7\n")
    second, miss = build(project, tools, cache)
    assert first != second and "cpp" in miss


def test_include_directory(seed, project):
    (project / "other").mkdir()
    (project / "other" / "o.h").write_text("#define OTHER 5\n")
    (project / "src" / "m.c").write_text('#include "o.h"\nint x = OTHER;\n')
    r = tc.compile(str(project / "src" / "m.c"), str(project / "out"), seed, includes=[str(project / "other")], stop="i")
    assert b"int x = 5;" in tc._read(r.path)


@pytest.mark.parametrize("text,passname,message", [
    ('#include "nothere.h"\n', "cpp", "nothere.h"),
    ("int x;\nf() { x = ; }\n", "c0", "m.c:2: Expression syntax"),
])
def test_errors(seed, project, text, passname, message):
    (project / "src" / "m.c").write_text(text)
    with pytest.raises(tc.ToolError) as e:
        tc.compile(str(project / "src" / "m.c"), str(project / "out"), seed, cache=tc.Cache(str(project / "cache")))
    assert e.value.passname == passname and e.value.status == 1 and message in e.value.output, str(e.value)
    assert passname in str(e.value) and not (project / "out" / "m.o").exists()
    # a failure is not cached
    with pytest.raises(tc.ToolError):
        tc.compile(str(project / "src" / "m.c"), str(project / "out"), seed, cache=tc.Cache(str(project / "cache")))


def test_assembler_and_linker_errors(seed, project):
    (project / "src" / "a.s").write_text("junk r99,\n")
    with pytest.raises(tc.ToolError) as e:
        tc.compile(str(project / "src" / "a.s"), str(project / "out"), seed)
    assert e.value.passname == "as" and "syntax error" in e.value.output
    (project / "src" / "m.c").write_text("main() { nowhere(); }\n")
    obj = tc.compile(str(project / "src" / "m.c"), str(project / "out"), seed).path
    with pytest.raises(tc.ToolError) as e:
        tc.link([obj], str(project / "out" / "p"), seed)
    assert e.value.passname == "ld" and "_nowhere" in e.value.output and not (project / "out" / "p").exists()


def test_parallel_callers(seed, project):
    """many callers of the same and of different sources with one empty cache give the results of a serial build"""
    for i in range(4):
        (project / "src" / ("p%d.c" % i)).write_text("int v%d = %d;\nf%d(a) { return(a * %d + v%d); }\n" % ((i,) * 5))
    sources = [str(project / "src" / ("p%d.c" % i)) for i in range(4)]
    serial = [tc._read(tc.compile(s, str(project / "serial"), seed, cache=None).path) for s in sources]
    cache = tc.Cache(str(project / "cache"))
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda k: tc._read(tc.compile(sources[k % 4], str(project / ("o%d" % k)), seed,
                                                          cache=cache).path), range(12)))
    assert got == [serial[k % 4] for k in range(12)]
    assert not [n for _, dirs, _ in os.walk(cache.path) for n in dirs if n.startswith("tmp.")]
    assert [tc._read(r.path) for r in tc.compile_many(sources, str(project / "many"), seed, cache=cache)] == serial


def test_seed_is_checked_and_repaired(seed, tmp_path):
    """a damaged seed tool is unpacked again; parallel first use works"""
    where = str(tmp_path / "seed")
    with ThreadPoolExecutor(3) as pool:
        assert list(pool.map(lambda _: tc.Seed(where).directory(), range(3))) == [where] * 3
    assert os.listdir(tmp_path) == ["seed"]
    with open(os.path.join(where, "lib", "c0"), "ab") as f:
        f.write(b"x")
    assert not tc.Seed(where)._good()
    tc.Seed(where).directory()
    assert tc.Seed(where)._good() and os.listdir(tmp_path) == ["seed"]


def test_wrong_seed_disk_is_refused(seed, tmp_path, monkeypatch):
    monkeypatch.setitem(tc.SEED_SHA256, "lib/c0", "0" * 64)
    with pytest.raises(tc.ToolError, match="lib/c0.*sha256"):
        tc.Seed(str(tmp_path / "seed")).directory()
    assert os.listdir(tmp_path) == []


def test_bootstrap_edit_must_match_once():
    for text in (b"nothing here", b"ab ab"):
        with pytest.raises(tc.ToolError, match="not once"):
            tc._edit({"f.c": text}, {"f.c": [("ab", "cd")]})
    files = {"f.c": b"x ab y"}
    tc._edit(files, {"f.c": [("ab", "cd")]})
    assert files["f.c"] == b"x cd y"


def test_bootstrap_edits_of_the_seed_compiler_only(seed, stage1):
    assert set(tc.bootstrap_edits(seed, tc.BOOTSTRAP_EDITS)) == {"c00.c"}
    assert set(tc.bootstrap_edits(seed, tc.C1_BOOTSTRAP_EDITS)) == {"c1.h", "c11.c", "c12.c"}
    assert tc.bootstrap_edits(stage1, tc.BOOTSTRAP_EDITS) == {}
    assert set(tc.bootstrap_edits(stage1, tc.C1_BOOTSTRAP_EDITS)) == {"c1.h", "c12.c"}


def test_bootstrap_edits_apply_to_the_tree():
    """the originals still contain each replaced text exactly once"""
    for name, changes in tc.BOOTSTRAP_EDITS.items():
        files = {name: tc._read(os.path.join(tc.CCOM, name))}
        tc._edit(files, {name: changes})
        assert files[name] != tc._read(os.path.join(tc.CCOM, name))
