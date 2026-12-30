"""Build programs with overlays for the tests of plan M1.2 and M1.3: C and assembler sources of tests/data/overlay,
linked by ld with -Z and -Y."""
import os
import re

import aout
import c1util
import tc

DATA = os.path.join(tc.env.ROOT, "tests", "data", "overlay")
SEEDJMP = os.path.join(tc.env.ROOT, "usr", "src", "lib", "libc", "z8001", "seed", "ovjmp.s")


def source(name):
    with open(os.path.join(DATA, name), encoding="ascii") as f:
        return f.read()


def pad(name, nops, add=0):
    """the text of an assembler module with the function _`name`(x) -> x + add behind `nops` instructions that do
    nothing: it runs through all of its pages"""
    return ("%s_ module\n$NONSEGMENTED\nconstant\n\tSP\t:= r15\n\tG\t:= global\n\tE\t:= entry\n\tPR\t:= procedure\n"
            "G\t_%s\tPR\nE\n%sld\tr2,%%2(SP)\nadd\tr2,#%d\nret\nend _%s\nend %s_\n"
            % (name, name, "nop\n" * nops, add, name, name))


def objects(tools, directory, files, opt=False):
    """compile {name: text} -> {name: path of the object}"""
    sources = c1util.write(directory, files)
    results = tc.compile_many(sources, os.path.join(str(directory), "obj"), tools, opt=opt)
    return {n: r.path for n, r in zip(files, results)}


def link(tools, objs, out, base, overlays=(), separate=True, options=()):
    """ld: `base` object names, then one -Z for each list of `overlays` and -Y -> path of the program"""
    items = list(options) + [objs[n] for n in base]
    for group in overlays:
        items += ["-Z"] + [objs[n] for n in group]
    if overlays:
        items += ["-Y"]
    tc.link(items, str(out), tools, separate=separate)
    return str(out)


def run(program, directory, *args, timeout=120):
    """-> (status, output)"""
    return tc.run_guest(str(program), list(args), str(directory), timeout=timeout)


def output(program, directory, *args, timeout=120):
    status, text = run(program, directory, *args, timeout=timeout)
    assert status == 0, "status %s\n%s" % (status, text[-2000:])
    return text


def load(path):
    with open(path, "rb") as f:
        return aout.read(f.read())


def symbol(o, name):
    """-> the one symbol `name` of a program"""
    found = [s for s in o.symbols if s.name == name]
    assert len(found) == 1, (name, found)
    return found[0]


def helpers_edited(tools, directory, edits):
    return tools.replace(helpers=tc.build_helpers(tools, os.path.join(str(directory), "libz"), edits=edits))


def edited(path, directory, edits):
    """a copy of the assembler source `path` with `edits` -> its path"""
    with open(path, "rb") as f:
        files = {"x": f.read()}
    tc._edit(files, {"x": edits})
    out = os.path.join(str(directory), os.path.basename(path))
    os.makedirs(str(directory), exist_ok=True)
    with open(out, "wb") as f:
        f.write(files["x"])
    return out
