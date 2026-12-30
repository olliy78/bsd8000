"""Helpers of the tests of the as of BSD 8000 (plan M1.1b)."""
import os
import re

import aout
import objconv
import tc
from objutil import guest

# the header c1 writes: a module and its names
HEAD = "c_ module\n$NONSEGMENTED\nconstant\n\tFP\t:= r14\n\tSP\t:= r15\n\tX\t:= external\n\tG\t:= global\n\tI\t:= internal\n" \
    "\tA\t:= array\n\tPR\t:= procedure\n\tE\t:= entry\n\tB\t:= byte\n\tW\t:= word\n\tBV\t:= bval\n\tWV\t:= wval\n\tLV\t:= lval\n" \
    "\tL\t:= label\n"
TAIL = "end c_\n"


def module(externals="", glob="", body=""):
    """the text of a module: `externals` X lines, `glob` items behind G, `body` (procedures) behind I"""
    text = HEAD + externals
    if glob:
        text += "G\n" + glob
    if body:
        text += "I\n" + body
    return text + TAIL


def function(name, body, label=None):
    return "G\t%s\tPR\n~~%s:\nE\n%send %s\n" % (label or name, name.lstrip("_") or name, body, label or name)


def assemble(program, directory, text, *args, timeout=60):
    """run `as` on {name: text} or the text of a.s -> objutil.Run; args default: -u -o a.o"""
    files = text if isinstance(text, dict) else {"a.s": text}
    files = {n: t.encode("latin-1") for n, t in files.items()}
    args = args or ("-u", "-o", "a.o") + tuple(files)
    return guest(program, str(directory), *args, files=files, timeout=timeout)


def ok(run, name="a.o"):
    """-> the object of a successful run, checked"""
    assert run.status == 0 and run.output == "", (run.status, run.output[:2000])
    data = run.read(name)
    assert aout.check_data(data) == []
    return aout.read(data)


def names(o):
    return [s.name for s in o.symbols]


def strip_debug(text):
    """without the lines "~name:=..." of c1, which the symbol table of the seed as cannot hold for a large module"""
    return re.sub(rb"(?m)^~.*\n", b"", text)


def compare(want, got):
    """the object of the seed as, converted, and that of the new one; names longer than 8 characters are cut by the
    seed as -> None, or what differs"""
    if want == got:
        return None
    a, b = aout.read(want), aout.read(got)
    why = [n for n in ("magic", "text", "data", "bss", "entry", "flag", "trel", "drel") if getattr(a, n) != getattr(b, n)]
    cut = [aout.Symbol(s.name[:8], s.type, s.value, s.ovly) for s in b.symbols]
    if cut != a.symbols:
        why.append("symbols")
    elif not why and all(len(s.name) <= 8 for s in b.symbols):
        why.append("the bytes of the file")
    return why or None


def both(seed_as, new_as, directory, text, timeout=300):
    """assemble the bytes `text` with both assemblers -> (seed object converted, new object); strips the debug lines
    when the seed as cannot hold the symbols"""
    def run(program, sub, t):
        r = guest(program, os.path.join(str(directory), sub), "-u", "-o", "a.o", "a.s", files={"a.s": t},
                  timeout=timeout)
        return r
    r = run(seed_as, "seed", text)
    if r.status != 0 and "symbol table overflow" in r.output:
        text = strip_debug(text)
        r = run(seed_as, "seed", text)
    assert r.status == 0, ("seed as", r.output[-2000:])
    n = run(new_as, "new", text)
    assert n.status == 0 and n.output == "", ("new as", n.status, n.output[-2000:])
    assert aout.check_data(n.read("a.o")) == []
    return objconv.convert_object(r.read("a.o")), n.read("a.o")
