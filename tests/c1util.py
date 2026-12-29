"""Helpers for the tests of c1: build and run programs with the stage 1 compiler."""
import os

import tc


def write(directory, files):
    os.makedirs(str(directory), exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(str(directory), name), "w") as f:
            f.write(text)
    return [os.path.join(str(directory), n) for n in files]


def build(tools, directory, files, opt=False, separate=True, jobs=None):
    """compile and link {name: text} -> path of the program"""
    sources = write(directory, files)
    results = tc.compile_many(sources, os.path.join(str(directory), "out"), tools, opt=opt, jobs=jobs)
    program = os.path.join(str(directory), "out", "a.out")
    tc.link([r.path for r in results], program, tools, separate=separate)
    return program


def run(program, directory, timeout=60):
    """-> output of the program, which must end with status 0"""
    status, output = tc.run_guest(program, [], str(directory), timeout=timeout)
    assert status == 0, "status %s\n%s" % (status, output[-2000:])
    return output


def compile_and_run(tools, directory, text, **kw):
    return run(build(tools, directory, {"t.c": text}, **kw), directory)


def assembler(tools, directory, text, **kw):
    """-> the assembler c1 writes for the C text"""
    source = write(directory, {"t.c": text})[0]
    r = tc.compile(source, os.path.join(str(directory), "out"), tools, stop="s", **kw)
    with open(r.path, encoding="latin-1") as f:
        return f.read()


def function(asm, name):
    """-> the lines of one function of the assembler text, from its entry to its `end`"""
    lines = asm.split("\n")
    start = lines.index("~~%s:" % name)
    return lines[start:lines.index("end _%s" % name, start)]
