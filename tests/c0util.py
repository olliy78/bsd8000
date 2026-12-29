"""Helpers for the tests of c0: run it on a source text, find records in its intermediate code."""
import os

import tc

CON, LCON, NAME = 21, 25, 20


def run(tools, directory, text, name="t.c", cache=tc.DEFAULT_CACHE, **kw):
    """-> Result of `c0` on `text` (Result.path: intermediate code, Result.strings: the string file)"""
    os.makedirs(directory, exist_ok=True)
    source = os.path.join(directory, name)
    with open(source, "w") as f:
        f.write(text)
    return tc.compile(source, os.path.join(directory, "out"), tools, stop="c0", cache=cache, **kw)


def code(result):
    return tc._read(result.path), tc._read(result.strings)


def word(data, at):
    """c0 writes a word with the low byte first"""
    return data[at] | data[at + 1] << 8


def constant(tools, directory, literal, **kw):
    """-> (operator, type, value) of the constant that is the only statement of a function"""
    data = code(run(tools, directory, "f(){\n %s;\n}\n" % literal, **kw))[0]
    start = data.index(b"\x70\xfe\x02\x00") + 4                     # LABEL 2: the body of the function
    op, mark, typ = data[start], data[start + 1], word(data, start + 2)
    assert mark == 0xfe and op in (CON, LCON), data[start:].hex()
    if op == CON:
        return op, typ, word(data, start + 4)
    return op, typ, word(data, start + 4) << 16 | word(data, start + 6)
