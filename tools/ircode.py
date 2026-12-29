"""Decoder for the intermediate files that c0 writes and c1 reads (doc/ccom.md, sections 1 and 2).

  python3 -I tools/ircode.py FILE...      print one record per line

decode(data) is strict: a missing operator mark, an unknown operator, an expression that does not leave exactly one
tree, or bytes after EOFC raise FormatError.  The operator numbers and the binary/unary property come from the sources
of c0 (c0.h, c05.c), so the decoder cannot drift away from them."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CCOM = os.path.join(ROOT, "usr", "src", "lib", "ccom")
MARK = 0o376
EXTERN = 12
BINARY, LEAF = 0o1, 0o400


class FormatError(Exception):
    pass


def defines(path):
    """-> {name: number} of the numeric #define lines of a header"""
    out = {}
    with open(path, encoding="latin-1") as f:
        for m in re.finditer(r"^#[ \t]*define[ \t]+(\w+)[ \t]+(0[0-7]*|[1-9][0-9]*)[ \t]*(?:/\*.*)?$", f.read(), re.M):
            out[m[1]] = int(m[2], 8 if m[2].startswith("0") else 10)
    return out


def _z8001(text):
    """a minimal #ifdef z8001/#else/#endif preprocessor (no nesting): keeps the z8001 branch"""
    out, keep, lines = [], [True], text.split("\n")
    for line in lines:
        s = line.strip()
        if s == "#ifdef z8001":
            keep.append(keep[-1])
        elif s == "#else" and len(keep) > 1:
            keep[-1] = not keep[-1]
        elif s == "#endif" and len(keep) > 1:
            keep.pop()
        elif keep[-1]:
            out.append(line)
    return "\n".join(out)


def opdope(path):
    """-> list of the flag words of `int opdope[]` in a C source, for the z8001 branch of any #ifdef"""
    with open(path, encoding="latin-1") as f:
        text = _z8001(f.read())
    body = re.search(r"int\s+opdope\[\]\s*=?\s*\{(.*?)\n\};?", text, re.S)[1]
    return [int(n, 8) for n in re.findall(r"^\s*(0[0-7]*)\s*,", body, re.M)]


# statement level records: operands as letters, N number, S name, F text
STATEMENT = {
    "EOFC": "", "SINIT": "N", "PROG": "", "DATA": "", "BSS": "", "SYMDEF": "S", "RETRN": "", "CSPACE": "SN",
    "SSPACE": "N", "EVEN": "", "SAVE": "", "SETSTK": "N", "PROFIL": "NS", "ASSEM": "F", "SNAME": "SN", "ANAME": "SN",
    "RNAME": "SN", "LABEL": "N", "NLABEL": "S", "RLABEL": "S", "BRANCH": "N", "SETREG": "N",
}
# expression level records with operands of their own: (operands after the type, trees taken from the stack)
SPECIAL = {"CON": ("N", 0), "LCON": ("NN", 0), "FCON": ("F", 0), "SFCON": ("F", 0), "FSEL": ("NN", 1), "STRASG": ("N", 1)}

_numbers = defines(os.path.join(CCOM, "c0.h"))
_dope = opdope(os.path.join(CCOM, "c05.c"))
NUMBER = {n: _numbers[n] for n in list(STATEMENT) + list(SPECIAL) + ["BDATA", "SWIT", "CBRANCH", "EXPR", "NAME", "XNULLOP"]}
_name = {v: k for k, v in NUMBER.items()}


def operators():
    """-> {number: name} of the operators that a tree node may have (below 200, everything but keywords and types)"""
    with open(os.path.join(CCOM, "c0.h"), encoding="latin-1") as f:
        text = f.read()
    part = text[text.index("  operators\n"):text.index("  types\n")]
    return {int(m[2]): m[1] for m in re.finditer(r"^#define\s+(\w+)\s+([1-9]\d*)\b", part, re.M) if int(m[2]) < 200}


OPERATOR = operators()
# in the syntax tree of c0 only: evaluated (SIZEOF), or turned into another operator before treeout()
NEVER_WRITTEN = {"SIZEOF", "MCALL", "CAST", "ETYPE", "LBRACK", "RBRACK", "LPARN", "RPARN", "DOT", "ARROW", "KEYW"}


def decode(data):
    """-> list of records (name, operand...); tree operators are (name, type, operand...)"""
    at, depth, out = 0, 0, []

    def fail(text):
        raise FormatError("offset %d: %s" % (at, text))

    def byte():
        nonlocal at
        if at >= len(data):
            fail("unexpected end of file")
        at += 1
        return data[at - 1]

    def number():
        low = byte()
        return low | byte() << 8

    def text():
        nonlocal at
        end = data.find(b"\0", at)
        if end < 0:
            fail("text without end")
        s = data[at:end].decode("latin-1")
        at = end + 1
        return s

    def operands(letters):
        return tuple(number() if c == "N" else text() for c in letters)

    while True:
        op = byte()
        if byte() != MARK:
            at -= 2
            fail("no operator mark")
        name = _name.get(op)
        if name in STATEMENT:
            if depth:
                fail("%s inside an expression" % name)
            out.append((name,) + operands(STATEMENT[name]))
            if name == "EOFC":
                if at != len(data):
                    fail("%d bytes after EOFC" % (len(data) - at))
                return out
        elif name == "BDATA":
            values = []
            while True:
                more = number()
                if more == 0:
                    break
                if more != 1:
                    fail("BDATA: %d instead of 0 or 1" % more)
                values.append(number())
            out.append((name,) + tuple(values))
        elif name == "SWIT":
            head, cases = operands("NN"), []
            while True:
                label = number()
                if label == 0:
                    break
                cases.append((label, number()))
            out.append((name,) + head + (tuple(cases),))
        elif name in ("CBRANCH", "EXPR"):
            if depth != 1:
                fail("%s with %d trees" % (name, depth))
            depth = 0
            out.append((name,) + operands("NNN" if name == "CBRANCH" else "N"))
        elif name == "NAME":
            storage, typ = operands("NN")
            out.append((name, typ, storage, text() if storage == EXTERN else number()))
            depth += 1
        elif name == "XNULLOP":
            out.append((name,))
            depth += 1
        else:
            if name in SPECIAL:
                letters, taken = SPECIAL[name]
            else:
                name, letters = OPERATOR.get(op), ""
                if name is None or name in NEVER_WRITTEN or op >= len(_dope) or _dope[op] & LEAF:
                    fail("unknown operator %d" % op)
                taken = 2 if _dope[op] & BINARY else 1
            if depth < taken:
                fail("%s with %d trees" % (name, depth))
            typ = number()
            out.append((name, typ) + operands(letters))
            depth += 1 - taken


def main(argv):
    for path in argv:
        with open(path, "rb") as f:
            for record in decode(f.read()):
                print(" ".join(str(x) for x in record))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
