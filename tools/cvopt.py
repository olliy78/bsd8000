"""The code table converter of c1: table.s (templates) -> assembler source for the seed `as`.

  python3 -I tools/cvopt.py [--data-strings] TABLE.s [OUT.s]

V7 builds the tables of its code generator with `cvopt <table.s | as` (cmd/c/cvopt.c): a header line `%a,n` names the
operand kinds that the indented template below it accepts.  This is a port of the Z8000 variant of that converter,
taken from mutos8k (tools/userspace/cvopt_z8k.py, only the forward direction; commit
fa076a00d8a360d28b4cc1da1e8bc5e874934979); it writes the dialect of the MUTOS `as` (PLZ/ASM).  c1 has no type letters
for unsigned char and unsigned long: it replaces these types before the tables are used (z8001/c14.c).

A header line has one or two operand descriptions: a degree letter (z zero, 1, r register, i, a addressable, e easy,
n any; also y x q), type letters (w word, i int, b char, f float, d double, u unsigned, s structure, l long, p pointer
to) and `*` (the operand is indirect)."""
import re
import sys

# degree letters of the header lines
DEGREES = {"a": 16, "i": 12, "z": 4, "r": 9, "1": 5, "e": 20, "n": 63, "y": 6, "x": 7, "q": 11}
TYPES = {"w": 1, "i": 2, "b": 3, "f": 4, "d": 5, "u": 9, "s": 6, "l": 8}


class Error(Exception):
    pass


class Source:
    def __init__(self, text):
        self.text, self.at = text, 0

    def get(self):
        if self.at >= len(self.text):
            return None
        self.at += 1
        return self.text[self.at - 1]

    def unget(self, c):
        if c is not None:
            self.at -= 1


def type_flag(source):
    """type letters -> the number stored in a table record"""
    flag = 0
    while True:
        c = source.get()
        if c in TYPES:
            flag = TYPES[c]
        elif c == "p":
            flag += 16
        else:
            source.unget(c)
            return flag


class Converter:
    """run() fills .strings = [(labels, bytes)] in output order, .lines (the table records as text) and .alias."""

    def __init__(self):
        self.strings = []
        self.pending = []       # names waiting for the next string
        self.lines = []
        self.alias = {}         # Ln -> name  (`% [name]`)
        self.current = None     # string being collected, or None
        self.in_string = False
        self.tab = 0

    def put(self, c):
        b = ord(c)
        if self.tab:
            self.tab = 0
            b += 0x80
        if self.in_string and self.current is not None:
            self.current.append(b)
        elif not self.in_string:
            self.lines.append(chr(b))

    def run(self, text):
        src = Source(text)
        labno = 1
        smode = nlflg = snlflg = ssmode = 0
        out, put = self.lines, self.put

        def record(degree, flag):
            c = src.get()
            if c == "*":
                degree += 0o100
            else:
                src.unget(c)
            out.append(".byte %o,%o" % (degree, flag))

        while True:
            c = src.get()
            if c is None:
                return
            if c not in "\n\t":
                nlflg = 0
            if ssmode != 0 and c != "%":
                ssmode = 0
                self.in_string = True
                self.current = bytearray()
                self.strings.append((self.pending, self.current))
                self.pending = []
                self.strings[-1][0].append("L%d" % labno)
                labno += 1
            if c == "\\":               # the next character is literal
                put(src.get())
                continue
            if c == ":":
                if not smode:
                    out.append("=.+2; 0")
                else:
                    put(":")
                continue
            if c == "A":
                d = src.get()
                if d in ("1", "2"):
                    put(chr(ord(d) + ord("A") - ord("1")))
                else:
                    put("O")
                    src.unget(d)
                continue
            if c == "B":
                put({"1": "C", "2": "D", "E": "L", "F": "P"}.get(src.get(), "?"))
                continue
            if c == "C":
                put(chr(ord(src.get()) + ord("E") - ord("1")))
                continue
            if c in "FHS":
                put({"F": "G", "H": "H", "S": "K"}[c])
                snlflg = 1
                t = ord("A")
                while True:
                    d = src.get()
                    if d == "*":
                        t += 1
                    elif d == "S":
                        t += 2
                    elif d == "C":
                        t += 4
                    elif d == "1":
                        t += 8
                    elif d == "2":
                        t += 16
                    else:
                        src.unget(d)
                        break
                put(chr(t))
                continue
            if c == "R":
                d = src.get()
                if d == "1":
                    put("J")
                else:
                    put("I")
                    src.unget(d)
                continue
            if c == "I":
                put("M")
                continue
            if c == "#":
                put("#" if src.get() == "1" else '"')
                continue
            if c == "%":
                if smode:
                    self.in_string = False
                if ssmode == 0:
                    p = src.get()
                    if p == "[":        # %[name:] labels the next string
                        name = ""
                        while True:
                            d = src.get()
                            if d == "]":
                                break
                            name += d
                        src.get()
                        self.pending.append(name.rstrip(":"))
                        continue
                    src.unget(p)
                while True:
                    c = src.get()
                    if c in (" ", "\t"):
                        continue
                    if c in DEGREES:
                        record(DEGREES[c], type_flag(src))
                    elif c == "c":
                        record(8, type_flag(src))
                    elif c == ",":
                        out.append(";")
                    elif c == "[":      # % [name]: these header lines use the template `name`
                        out.append("L%d=" % labno)
                        labno += 1
                        name = ""
                        while True:
                            d = src.get()
                            if d == "]":
                                break
                            name += d
                        out.append(name)
                        ssmode = smode = 0
                        break
                    elif c == "\n":
                        out.append("\nL%d\n" % labno)
                        ssmode = 1
                        nlflg = 1
                        smode = 1
                        break
                    else:
                        put(c)
                continue
            if c == "\t":
                if nlflg:
                    nlflg = 0
                elif smode:
                    self.tab += 1
                else:
                    put("\t")
                continue
            if c == "\n":
                if not smode:
                    put("\n")
                    continue
                if nlflg:
                    nlflg = 0
                    self.current.append(0)
                    self.current = None
                    self.in_string = False
                    smode = 0
                    continue
                if not snlflg:
                    self.current.append(10)
                snlflg = 0
                nlflg = 1
                continue
            put(c)


def assemble_model(text):
    """table.s -> (converter, text bytes, data bytes, labels {name: (section, offset)}, text refs, data refs)"""
    cv = Converter()
    cv.run(text)
    tb = bytearray()
    labels = {}
    refs = {"T": [], "D": []}           # (offset, label) of word pointers
    for names, data in cv.strings:
        for n in names:
            labels[n] = ("T", len(tb))
        tb += data
    if len(tb) & 1:
        tb.append(0)
    db = bytearray()
    section = "T"
    lines = "".join(cv.lines).split("\n")
    i = 0
    while i < len(lines):
        z = lines[i].strip()
        i += 1
        if not z or z.startswith("/"):
            continue
        out = tb if section == "T" else db
        if z == ".data":
            section = "D"
        elif z == ".text":
            section = "T"
        elif z.startswith(".globl"):
            pass
        elif z.startswith(".byte"):
            for part in z.split(";"):
                a, b = part[len(".byte"):].strip().split(",")
                out += bytes((int(a, 8), int(b, 8)))
            label = lines[i].strip()
            i += 1
            out += b"\0\0"
            refs[section].append((len(out) - 2, label))
        elif z.endswith("=.") and not z.startswith("L"):
            labels[z[:-2]] = (section, len(out))
        elif z.endswith("=.+2; 0"):
            out += b"\0\0"
            labels[z.split("=")[0]] = (section, len(out))
        elif re.match(r"L\d+=", z):
            a, b = z.split("=")
            cv.alias[a] = b
        elif z.startswith("wv"):
            for token in z[2:].replace(" ", "").split(","):
                if re.fullmatch(r"\d+", token):
                    out += int(token).to_bytes(2, "big")
                else:
                    out += b"\0\0"
                    refs[section].append((len(out) - 2, token))
        elif z == "0":
            out += b"\0\0"
        else:
            raise Error("unknown line in the table records: %r" % z)
    return cv, tb, db, labels, refs["T"], refs["D"]


HEAD = """$NONSEGMENTED
constant
\tFP\t:= r14
\tSP\t:= r15
\tX\t:= external
\tG\t:= global
\tI\t:= internal
\tA\t:= array
\tPR\t:= procedure
\tE\t:= entry
\tB\t:= byte
\tW\t:= word
\tBV\t:= bval
\tWV\t:= wval
\tLV\t:= lval
\tL\t:= label"""


def convert(text, data_strings=False):
    """table.s -> assembler module.  The templates go to the text segment, as in MUTOS; data_strings puts them into the
    data segment, which a c1 with separate instruction and data space needs."""
    cv, tb, db, labels, trefs, drefs = assemble_model(text)
    name = lambda n: cv.alias.get(n, n)         # noqa: E731
    at = {"T": {}, "D": {}}
    for n, (section, off) in labels.items():
        at[section].setdefault(off, []).append(n)
    for n in [r[1] for r in trefs + drefs]:
        if name(n) not in labels:
            raise Error("undefined label " + n)

    def dump(buf, here, refs, is_global):
        refs = {off: name(n) for off, n in refs}
        out, off, run = [], 0, []

        def flush():
            while run:
                out.append(";".join(run[:16]))
                del run[:16]
        while off < len(buf):
            if off in here:
                flush()
                for n in here[off]:
                    if is_global:
                        out.extend(["G", n + "\tL"])
                    out.append(n + ":")
            if off in refs:
                flush()
                out.append("WV " + refs[off])
                off += 2
                continue
            run.append("BV %%%X" % buf[off])
            off += 1
        flush()
        out.extend(n + ":" for n in here.get(len(buf), []))
        return out

    if data_strings:
        t = ["table_ module", HEAD, "I"] + dump(tb, at["T"], trefs, False)
    else:
        t = ["table_ module", HEAD, "G\t_table\tPR", "E", "_table:"]
        t += dump(tb, at["T"], trefs, False)
        t += ["end _table", "I"]
    t += dump(db, at["D"], drefs, True)
    t.append("end table_")
    return "\n".join(t) + "\n"


def main(argv):
    data_strings = argv[:1] == ["--data-strings"]
    if data_strings:
        argv = argv[1:]
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    with open(argv[0]) as f:
        text = convert(f.read(), data_strings)
    if len(argv) == 2:
        with open(argv[1], "w") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
