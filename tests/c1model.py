"""Generator of test programs for c1, with an independent model of 16 bit C as the 2.11BSD compiler defines it.

A case is one K&R function that computes something and prints the result with p() (or q() for double).  The model
computes the same lines in Python.  Rules of the model (those of the PL500 compiler, c01.c build() and c12.c):

  * `unsigned char` promotes to `unsigned` (unsigned preserving), plain `char` is signed;
  * int sized: the operation is unsigned when an operand is unsigned;
  * one long operand: the type of the long one; two long operands: the type of the LEFT one (so `long / unsigned
    long` is signed and `unsigned long / long` is not);
  * >> is logical when either operand is unsigned, the count included (PL500: c12 turns it into ULSH)."""
import random

TYPES = ("c", "uc", "i", "u", "l", "ul")
CNAME = {"c": "char", "uc": "unsigned char", "i": "int", "u": "unsigned", "l": "long", "ul": "unsigned long",
         "d": "double"}
BITS = {"c": 8, "uc": 8, "i": 16, "u": 16, "l": 32, "ul": 32}
SIGNED = {"c", "i", "l"}
EDGES = (0, 1, -1, 2, 3, 7, 127, 128, 255, 0x1234, 0x7fff, 0x8000, 0xfffe, 0xffff, 100000, 0x7fffffff, 0x80000000,
         0xffffffff)
ARITH = ("+", "-", "*", "/", "%", "&", "|", "^")
SHIFT = ("<<", ">>")
RELAT = ("==", "!=", "<", "<=", ">", ">=")
LOGIC = ("&&", "||")
BINARY = ARITH + SHIFT + RELAT + LOGIC
# K constant, R register, A auto, S static, X extern, P through pointer, C argument, F function result, E element
POSITIONS = "KRASXPCFE"
LVALUES = "RASXPCE"
PER_FILE = 70


def wrap(v, t):
    if t == "d":
        return float(v)
    v = int(v) & ((1 << BITS[t]) - 1)
    if t in SIGNED and v >> (BITS[t] - 1):
        v -= 1 << BITS[t]
    return v


def prom(t):
    return {"c": "i", "uc": "u"}.get(t, t)


def islong(t):
    return t in ("l", "ul")


def arith_type(a, b):
    """types of the operands -> type of an arithmetic operation"""
    if "d" in (a, b):
        return "d"
    a, b = prom(a), prom(b)
    if islong(a):
        return a
    if islong(b):
        return b
    return "u" if "u" in (a, b) else "i"


def defined(op, a, ta, b, tb, assign=False):
    """False where C (or the machine) does not define the result, or the case is left out"""
    if op in SHIFT:
        if ta == "d" or tb == "d" or (islong(tb) and not islong(ta)):
            return False
        # `signed >> unsigned`: PL500 shifts logically only where c12 still sees the unsigned type of the count
        if op == ">>" and ta in SIGNED and prom(tb) in ("u", "ul"):
            return False
        return 0 <= b < (32 if islong(ta) else 16)
    if "d" in (ta, tb) and op in ("%", "&", "|", "^"):
        return False
    if op in ("/", "%"):
        rt = arith_type(ta, tb)
        x, y = wrap(a, rt), wrap(b, rt)
        if y == 0:
            return False
        if rt in SIGNED and y == -1 and x == -(1 << (BITS[rt] - 1)):
            return False
    return True


def binary(op, a, ta, b, tb):
    """-> (value, type) of `a op b`"""
    if op == "&&":
        return int(bool(a) and bool(b)), "i"
    if op == "||":
        return int(bool(a) or bool(b)), "i"
    if op in SHIFT:
        rt = prom(ta) if islong(ta) else ("u" if "u" in (prom(ta), prom(tb)) else "i")
        logical = bool({prom(ta), prom(tb)} & {"u", "ul"})
        x = wrap(a, rt)
        if op == "<<":
            return wrap(x << b, rt), rt
        if logical:
            x &= (1 << BITS[rt]) - 1
        return wrap(x >> b, rt), rt
    rt = arith_type(ta, tb)
    x, y = wrap(a, rt), wrap(b, rt)
    if op in RELAT:
        return int({"==": x == y, "!=": x != y, "<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]), "i"
    if op in ("/", "%"):
        if rt == "d":
            return x / y, rt
        q = abs(x) // abs(y)
        if (x < 0) != (y < 0):
            q = -q
        return wrap(q if op == "/" else x - q * y, rt), rt
    v = {"+": lambda: x + y, "-": lambda: x - y, "*": lambda: x * y, "&": lambda: x & y, "|": lambda: x | y,
         "^": lambda: x ^ y}[op]()
    return wrap(v, rt), rt


def literal(v, t):
    if t == "d":
        return "(%r)" % float(v)
    if t == "c":
        return "(%d)" % v
    if t == "uc":
        return "(unsigned char)%d" % v
    if t == "i":
        return "(-32767-1)" if v == -32768 else "(%d)" % v
    if t == "u":
        return "(unsigned)%s" % literal(wrap(v, "i"), "i")
    s = wrap(v, "l")
    text = "(-2147483647L-1)" if s == -(1 << 31) else "(%dL)" % s
    return text if t == "l" else "(unsigned long)" + text


class Case:
    """The declarations, statements and expected output of one test function."""

    def __init__(self, name):
        self.name, self.glob, self.decl, self.body, self.params, self.args, self.out = name, [], [], [], [], [], []
        self.n = 0

    def operand(self, pos, v, t, lvalue=False):
        """-> C expression for a value v of type t in position pos"""
        self.n += 1
        x = "v%d" % self.n
        lit, ty = literal(v, t), CNAME[t]
        if pos == "R" and (islong(t) or t == "d"):
            pos = "A"
        if pos == "K" and not lvalue:
            return lit
        if pos == "F" and not lvalue:
            return "id%s(%s)" % (t, lit)
        if pos in "RA":
            self.decl.append("%s%s %s;" % ("register " if pos == "R" else "", ty, x))
        elif pos == "S":
            self.decl.append("static %s %s = %s;" % (ty, x, lit))
            return x
        elif pos == "X":
            x = "g%d_%s" % (self.n, self.name[1:])         # as and ld keep 8 characters with the "_"
            self.glob.append("%s %s = %s;" % (ty, x, lit))
            return x
        elif pos == "P":
            self.decl.append("%s %s, *p%s;" % (ty, x, x))
            self.body.append("p%s = &%s;" % (x, x))
            self.body.append("*p%s = %s;" % (x, lit))
            return "(*p%s)" % x
        elif pos == "C":
            self.params.append((x, ty))
            self.args.append(lit)
            return x
        elif pos == "E":
            self.decl.append("%s %s[3];" % (ty, x))
            self.decl.append("int k%s;" % x)
            self.body.append("k%s = 1;" % x)
            self.body.append("%s[k%s] = %s;" % (x, x, lit))
            return "%s[k%s]" % (x, x)
        else:
            raise ValueError(pos)
        self.body.append("%s = %s;" % (x, lit))
        return x

    def show(self, expr, v, t):
        """print the value of expr, expected v of type t"""
        if t == "d":
            self.body.append("q(%s);" % expr)
            self.out.append(int(v / 65536) if abs(v) > 1e8 else int(v * 16))
        else:
            # a cast would repaint the operation as signed (c0, doc/ccom.md)
            self.body.append(("p(%s);" if t == "ul" else "p((long)(%s));") % expr)
            self.out.append(wrap(v, "l"))

    def text(self):
        out = list(self.glob)
        out.append("static %s(%s)" % (self.name, ", ".join(x for x, _ in self.params)))
        out += ["%s %s;" % (ty, x) for x, ty in self.params]
        out.append("{")
        out += ["\t" + d for d in self.decl]
        out += ["\t" + s for s in self.body]
        out.append("}")
        return "\n".join(out) + "\n"

    def call(self):
        return "%s(%s);" % (self.name, ", ".join(self.args))


def values(rng, t):
    if t == "d":
        return float(rng.choice((0, 1, -1, 2, 7, 127, 128, 255, 1000, -1000, 32767, -32768, 0.5, -2.5, 65535, 100000)))
    return wrap(rng.choice(EDGES), t)


def minus_in_double(ta, a, tb, b):
    """a constant unsigned long of 2^31 and more becomes a negative double (PL500 c12, constant folding)"""
    return "d" in (ta, tb) and any(t == "ul" and wrap(v, t) >= 1 << 31 for t, v in ((ta, a), (tb, b)))


def operands(rng, op, ta, tb, assign):
    for _ in range(200):
        a, b = values(rng, ta), values(rng, tb)
        if op in SHIFT:
            b = wrap(rng.choice((0, 1, 7, 8, 15, 16, 24, 31)), tb)
        elif rng.random() < 0.25 and op in ARITH and tb != "d":
            b = wrap(1 << rng.randrange(BITS[tb]), tb)          # powers of two: shifts and masks
        if defined(op, a, ta, b, tb, assign) and not minus_in_double(ta, a, tb, b):
            return a, b
    return None


def binary_case(rng, name, op, ta, tb, usage):
    """usage: v value, t store into a variable, c condition, o op-assign, e op-assign for the side effect"""
    values_ = operands(rng, op, ta, tb, usage in "oe")
    if values_ is None:
        return None
    a, b = values_
    case = Case(name)
    lv = usage in "oe"
    pa = rng.choice(LVALUES if lv else POSITIONS)
    pb = rng.choice(POSITIONS)
    x = case.operand(pa, a, ta, lvalue=lv)
    y = case.operand(pb, b, tb)
    if "d" in (ta, tb) and op in ARITH and usage in "vt":
        r, rt = binary(op, a, ta, b, tb)
        if abs(r) > 1e9:
            return None
    if usage == "v":
        r, rt = binary(op, a, ta, b, tb)
        case.show("%s %s %s" % (x, op, y), r, rt)
    elif usage == "t":
        r, rt = binary(op, a, ta, b, tb)
        t = rng.choice(TYPES)
        if rt == "d" and not fits(r, t):
            return None
        case.decl.append("%s r;" % CNAME[t])
        case.body.append("r = %s %s %s;" % (x, op, y))
        case.show("r", wrap(r, t), prom(t))
    elif usage == "c":
        r, rt = binary(op, a, ta, b, tb)
        form = rng.choice(("if (%s) p(1L); else p(0L);", "if (!(%s)) p(0L); else p(1L);",
                           "if ((%s) && one) p(1L); else p(0L);", "p((%s) ? 1L : 0L);",
                           "if ((%s) != 0) p(1L); else p(0L);"))
        case.body.append(form % ("%s %s %s" % (x, op, y)))
        case.out.append(int(r != 0))
    else:
        r, rt = binary(op, a, ta, b, tb)
        if rt == "d" and not fits(r, ta):
            return None
        new = wrap(r, ta)
        if usage == "o":
            case.show("%s %s= %s" % (x, op, y), new, prom(ta))
        else:
            case.body.append("%s %s= %s;" % (x, op, y))
        case.show(x, new, prom(ta))
    return case


def fits(v, t):
    """is the conversion of the double v to type t defined (and as PL500 does it: unsigned long only below 2^31)"""
    if t == "d":
        return True
    if t in ("uc", "u"):
        return -(1 << 31) < v < (1 << 31)
    bits = 31 if t == "ul" else BITS[t] - 1
    return -(1 << bits) - 1 < v < (1 << bits)


UNARY = ("-", "~", "!", "++x", "--x", "x++", "x--", "cast", "test", "?:")


def unary_case(rng, name, op, t, usage):
    case = Case(name)
    a = values(rng, t)
    pos = rng.choice(LVALUES if op in ("++x", "--x", "x++", "x--") else POSITIONS)
    if t == "d" and op in ("~", "++x", "--x", "x++", "x--"):
        return None
    if op in ("++x", "--x", "x++", "x--"):
        x = case.operand(pos, a, t, lvalue=True)
        step = 1 if "+" in op else -1
        new = wrap(a + step, t)
        e = op.replace("x", x)
        if usage == "c":
            case.body.append("if (%s) p(1L); else p(0L);" % e)
            case.out.append(int((a if op[0] == "x" else new) != 0))
        elif usage == "e":
            case.body.append(e + ";")
        else:
            case.show(e, a if op[0] == "x" else new, prom(t))
        case.show(x, new, prom(t))
        return case
    x = case.operand(pos, a, t)
    if op in ("-", "~", "!"):
        rt = "i" if op == "!" else prom(t)
        r = int(not a) if op == "!" else wrap(-a if op == "-" else ~a, rt)
        case.show(op + x, r, rt)
    elif op == "test":
        form = rng.choice(("if (%s) p(1L); else p(0L);", "if (!%s) p(0L); else p(1L);",
                           "while (%s) { p(1L); break; } if (!(%s && one)) p(0L);"))
        case.body.append(form.replace("%s", x))
        case.out.append(int(a != 0))
    elif op == "cast":
        to = rng.choice(TYPES + ("d",))
        if t == "d" and not fits(a, to) or minus_in_double(t, a, to, 0):
            return None
        if usage == "t":
            case.decl.append("%s r;" % CNAME[to])
            case.body.append("r = %s;" % x)
            case.show("r", wrap(a, to), prom(to))
        else:
            case.show("(%s)%s" % (CNAME[to], x), wrap(a, to), prom(to))
    else:
        tb = rng.choice(TYPES)
        b = values(rng, tb)
        if minus_in_double(t, a, tb, b):
            return None
        c = rng.choice((0, 1))
        cond = case.operand(rng.choice(POSITIONS), wrap(c * rng.choice((1, 128, 255)), "i"), "i")
        y = case.operand(rng.choice(POSITIONS), b, tb)
        rt = arith_type(t, tb) if (t, tb) != ("d", "d") else "d"
        r = wrap(a if c else b, rt)
        case.show("%s ? %s : %s" % (cond, x, y), r, rt)
    return case


def cases(seed, scale=1):
    """-> [Case]: every operator with every pair of types, every unary operator with every type"""
    rng = random.Random(seed)
    out = []

    def add(make, *args):
        for _ in range(20):
            case = make(rng, "t%d" % len(out), *args)
            if case is not None:
                out.append(case)
                return

    for _ in range(scale):
        for op in BINARY:
            for ta in TYPES:
                for tb in TYPES:
                    lvalue_ok = op not in RELAT + LOGIC
                    add(binary_case, op, ta, tb, rng.choice("vtcoe" if lvalue_ok else "vtc"))
                    if op in ARITH + SHIFT:
                        add(binary_case, op, ta, tb, rng.choice("oe"))
        for op in ("+", "-", "*", "/") + RELAT:
            for t in TYPES + ("d",):
                for pair in (("d", t), (t, "d")):
                    add(binary_case, op, pair[0], pair[1],
                        rng.choice("vtc" if op in RELAT else "vtcoe" if pair[0] != "d" else "vtoe"))
        for op in UNARY:
            for t in TYPES + ("d",):
                for _ in range(3 if op == "cast" else 1):
                    add(unary_case, op, t, rng.choice("vtce"))
    return out


PRELUDE = """extern int one;
extern p(), q();
"""


def support():
    """the functions every program needs: output and the identity functions"""
    text = 'p(v)\nlong v;\n{\n\tprintf("%ld\\n", v);\n}\nq(v)\ndouble v;\n{\n\tif (v > 1e8 || v < -1e8) p((long)(v / 65536));\n\telse p((long)(v * 16));\n}\n'
    for t in TYPES + ("d",):
        text += "%s\nid%s(x)\n%s x;\n{\n\treturn(x);\n}\n" % (CNAME[t], t, CNAME[t])
    return text


def declarations():
    return "".join("%s id%s();\n" % (CNAME[t], t) for t in TYPES + ("d",))


def programs(all_cases, size=4 * PER_FILE):
    """the cases in portions whose code fits into the 64 K of one program -> [program()]"""
    return [program(all_cases[i:i + size]) for i in range(0, len(all_cases), size)]


def program(all_cases):
    """-> ({file name: text}, [(case name, expected line)])"""
    files = {"sup.c": support()}
    groups = [all_cases[i:i + PER_FILE] for i in range(0, len(all_cases), PER_FILE)]
    for n, group in enumerate(groups):
        text = PRELUDE + declarations() + "".join(c.text() for c in group)
        text += "g%d()\n{\n%s}\n" % (n, "".join("\t%s\n" % c.call() for c in group))
        files["m%d.c" % n] = text
    files["main.c"] = "int one = 1;\nmain()\n{\n%s\texit(0);\n}\n" % "".join("\tg%d();\n" % n for n in range(len(groups)))
    expected = [(c.name, v) for c in all_cases for v in c.out]
    return files, expected
