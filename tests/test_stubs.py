"""design/stubs.txt lists exactly the stubs of usr/src/sys/z8001/stubs.c, and no function of sys/pdp that the
design keeps or rewrites is lost: it is in the sources of the kernel or in that list (plan M3.2)."""
import os
import re

import env

SYS = os.path.join(env.ROOT, "usr", "src", "sys")
PACKAGES = ("M3.3", "M3.4", "M3.5", "M5.3")
# genassym is a program of its own; its main is no function of the kernel
NOT_OF_THE_KERNEL = {("genassym.c", "main")}


def read(*path):
    with open(os.path.join(*path), encoding="latin-1") as f:
        return f.read()


def table():
    """-> ({name: (package, C name)}, {data name: package}, [(file, function, package)])"""
    stubs, data, places = {}, {}, []
    for line in read(env.ROOT, "design", "stubs.txt").splitlines():
        words = line.split("#")[0].split()
        if not words:
            continue
        if words[0] == "data":
            data[words[1]] = words[2]
        elif words[0] == "place":
            places.append((words[1], words[2], words[3]))
        else:
            assert words[0] not in stubs, words
            stubs[words[0]] = (words[1], words[2] if len(words) > 2 else words[0])
    return stubs, data, places


def source_stubs(text):
    """{C name: the name it gives to panic()}"""
    return dict(re.findall(r'^(\w+)\(\)\s*\{\s*panic\("(\w+)"\);\s*\}', text, re.M))


def defined(text):
    """the functions a source defines: C definitions at the start of a line, labels of the assembler"""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return set(re.findall(r"^(?:[A-Za-z_][\w \t*]*?[ \t*])?(\w+)\s*\([^;{}\n]*\)[ \t]*(?:\{.*)?$", text, re.M))


def kernel_names():
    """the functions of sys/z8001 without stubs.c"""
    names = set()
    directory = os.path.join(SYS, "z8001")
    for name in sorted(os.listdir(directory)):
        if name.endswith(".c") and name != "stubs.c":
            names |= defined(read(directory, name))
        elif name.endswith(".s"):
            names |= {n.lstrip("_") for n in re.findall(r"^(\w+):", read(directory, name), re.M)}
    return names


def pdp_functions():
    out = []
    for line in read(env.ROOT, "design", "pdp_functions.txt").splitlines():
        words = line.split("#")[0].split()
        if words and words[2] in ("keep", "rewrite"):
            out.append((words[0], words[1]))
    return out


def lost(stubs):
    names = kernel_names() | set(table()[1])      # icode is data
    return [(f, n) for f, n in pdp_functions() if n not in stubs and n not in names and (f, n) not in NOT_OF_THE_KERNEL]


def test_the_list_is_the_source():
    stubs, data, places = table()
    found = source_stubs(read(SYS, "z8001", "stubs.c"))
    assert {c for _, c in stubs.values()} == set(found)
    assert {c: found[c] for _, c in stubs.values()} == {c: n for n, (_, c) in stubs.items()}
    assert all(p in PACKAGES for p, _ in stubs.values())
    text = read(SYS, "z8001", "stubs.c")
    for name, package in data.items():
        assert package in PACKAGES and re.search(r"^\w+\s+%s\b" % name, text, re.M), name


def test_every_listed_place_exists():
    for name, function, package in table()[2]:
        assert package in PACKAGES and function in defined(read(SYS, name)), (name, function)


def test_nothing_of_sys_pdp_is_lost():
    assert lost(table()[0]) == []


def test_counter_a_stub_that_is_not_listed():
    stubs = table()[0]
    del stubs["disklabelalloc"]
    assert lost(stubs) == [("machdep2.c", "disklabelalloc")]
    assert set(source_stubs('newstub() { panic("newstub"); }\n')) - {c for _, c in stubs.values()} == {"newstub"}
