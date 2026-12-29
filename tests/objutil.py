"""Helpers of the tests of the object file tools (plan M1.1): synthetic objects and guest runs."""
import os
import subprocess

import aout
import tc

T, D, B, U, A = aout.N_TEXT, aout.N_DATA, aout.N_BSS, aout.N_UNDF, aout.N_ABS
X = aout.N_EXT


def sym(name, kind, value=0):
    return aout.Symbol(name, kind, value)


def obj(text=(), data=(), bss=0, symbols=(), trel=None, drel=None, magic=aout.A_MAGIC1):
    """an object file from lists of words; relocation words default to 0"""
    text, data = list(text), list(data)
    o = aout.Object(magic=magic, text=aout.pack_words(text), data=aout.pack_words(data), bss=bss, symbols=list(symbols),
                    trel=list(trel or [0] * len(text)), drel=list(drel or [0] * len(data)))
    return aout.write(o)


def define(name, value=0, words=1, kind=T):
    """an object with one global symbol"""
    if kind == T:
        return obj(text=[0x1111] * words, symbols=[sym(name, X | T, value)])
    if kind == D:
        return obj(data=[0x2222] * words, symbols=[sym(name, X | D, value)])
    if kind == B:
        return obj(bss=2 * words, symbols=[sym(name, X | B, value)])
    return obj(symbols=[sym(name, X | kind, value)])


def ref(name, words=1):
    """an object whose text holds the address of the external `name`"""
    return obj(text=[0] * words, symbols=[sym(name, X | U)], trel=[aout.reloc(aout.R_EXT, 0)] * words)


def archive(members, ranlib=True, date=None):
    """[(name, object)] -> an archive; `date` replaces the date of the table of contents"""
    ms = [aout.Member(n, d) for n, d in members]
    if not ranlib:
        return aout.write_archive(ms)
    table = aout.toc(ms) if date is None else aout.toc(ms, date)
    return aout.write_archive([table] + ms)


class Run:
    def __init__(self, status, output, directory):
        self.status, self.output, self.directory = status, output, directory

    def read(self, name="a.out"):
        with open(os.path.join(self.directory, name), "rb") as f:
            return f.read()

    def obj(self, name="a.out"):
        return aout.read(self.read(name))

    def exists(self, name):
        return os.path.exists(os.path.join(self.directory, name))

    def executable(self, name="a.out"):
        return os.access(os.path.join(self.directory, name), os.X_OK)


def guest(program, directory, *args, files=None, timeout=60):
    """write `files` ({name: bytes}) into `directory` and run `program` there"""
    os.makedirs(directory, exist_ok=True)
    for name, data in (files or {}).items():
        os.makedirs(os.path.dirname(os.path.join(directory, name)), exist_ok=True)
        with open(os.path.join(directory, name), "wb") as f:
            f.write(data)
    # the tools finish in seconds; a broken one of a counter-check may loop
    status, output = tc.run_guest(str(program), list(args), str(directory), timeout=timeout)
    return Run(status, output, str(directory))


def symbols(o):
    """{name: (type, value)} of the external symbols"""
    return {s.name: (s.type, s.value) for s in o.symbols if s.type & X}
