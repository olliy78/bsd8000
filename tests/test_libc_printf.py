"""printf, sprintf, fprintf, snprintf and the scanf family of the libc of 2.11BSD against the host's (plan M1.6).  The
same portable program is built by both.  Where PL500 differs by design (its own digit generation, doc/libc.md) the
expected text is given here."""
import random

import pytest

import libcutil
import tc

pytestmark = pytest.mark.system

INT_FORMATS = ["%d", "%i", "%5d", "%-5d|", "%05d", "%+d", "% d", "%+05d", "%.3d", "%8.3d", "%-8.3d|", "%.0d", "%hd",
               "%10d", "%-+8d|", "% 05d"]
UNS_FORMATS = ["%u", "%o", "%x", "%X", "%#o", "%#x", "%#X", "%08x", "%-6o|", "%#010x", "%.5u", "%7.4X", "%#.4o", "%hu",
               "%#-8x|"]
LONG_FORMATS = ["%ld", "%li", "%12ld", "%-12ld|", "%012ld", "%+ld", "% ld", "%.10ld", "%+015ld", "%D"]
ULONG_FORMATS = ["%lu", "%lo", "%lx", "%lX", "%#lo", "%#lx", "%#lX", "%012lx", "%#012lx", "%.9lu"]
STR_FORMATS = ["%s", "%10s", "%-10s|", "%.3s", "%8.2s", "%-8.5s|", "%.0s|", "%.20s", "%3s"]
CHR_FORMATS = ["%c", "%5c", "%-5c|"]
INTS = [0, 1, -1, 7, 8, 9, 10, 99, 100, 255, 256, 1234, -1234, 32767, -32767, -32768, 4096]
UINTS = [0, 1, 7, 8, 9, 15, 16, 255, 4095, 4096, 32767]
LONGS = [0, 1, -1, 32767, 32768, -32769, 65535, 65536, 100000, -100000, 2147483647, -2147483647, -2147483648,
         1000000000, 123456789]
ULONGS = [0, 1, 8, 255, 65535, 65536, 0x12345678, 0x7fffffff, 100000, 3999999999 // 2]
STRINGS = ["", "a", "abc", "hello world", "0123456789abcdefghij"]


def c_long(v):
    return "(-2147483647L - 1)" if v == -2147483648 else "%dL" % v


def cstr(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def program(cases, per_file=300):
    """cases [(format, argument text)] -> {name: C source}; each prints one line per case (the count of sprintf, the text)"""
    head = "#include <stdio.h>\n#include <string.h>\n"
    files, calls = {}, []
    for m in range(0, len(cases), per_file):
        out = [head, "extern char b[];\nextern int n;\n"]
        part = cases[m:m + per_file]
        for k in range(0, len(part), 40):
            name = "f%d_%d" % (m // per_file, k // 40)
            calls.append(name)
            out.append("void\n%s()\n{\n" % name)
            for f, args in part[k:k + 40]:
                out.append('n = sprintf(b, %s, %s);\nprintf("%%d [%%s] %%d\\n", n >= 0, b, (int)strlen(b));\n' %
                           (cstr(f), args))
            out.append("}\n")
        files["m%d.c" % (m // per_file)] = "".join(out)
    files["main.c"] = head + "char b[900];\nint n;\n" + "".join("void %s();\n" % c for c in calls) + \
        "int\nmain()\n{\n" + "".join("%s();\n" % c for c in calls) + "return (0);\n}\n"
    return files


def integer_cases():
    cases = [(f, str(v) if v != -32768 else "(-32767 - 1)") for f in INT_FORMATS for v in INTS]
    cases += [(f, str(v)) for f in UNS_FORMATS for v in UINTS]
    cases += [(f, c_long(v)) for f in LONG_FORMATS for v in LONGS if not f.endswith("D")]
    cases += [(f, c_long(v)) for f in ULONG_FORMATS for v in ULONGS]
    cases += [(f, cstr(s)) for f in STR_FORMATS for s in STRINGS]
    cases += [(f, "'%s'" % c) for f in CHR_FORMATS for c in "aZ 9~"]
    cases += [("%*d|", "%d, %d" % (w, v)) for w in (0, 3, 8, -8) for v in (5, -5)]
    cases += [("%.*d|", "%d, %d" % (p, v)) for p in (0, 3, 8) for v in (5, -5)]
    cases += [("%-*.*s|", "%d, %d, %s" % (w, p, cstr("abcdef"))) for w in (0, 4, 12) for p in (0, 2, 9)]
    cases += [("100%% %d%c%s|%5.1s|", "%d, 'x', \"yz\", \"qr\"" % v) for v in (1, -2)]
    cases += [("%d %ld %d %lu %c %s %lx %d", "1, 70000L, -3, 80000L, 'c', \"str\", 0x10000L, 9")]
    return cases


def doubles():
    """fixed edge values and random ones whose decimal form has few digits, so that both libraries agree"""
    rng = random.Random("printf doubles")
    values = [0.0, 1.0, -1.0, 0.1, -0.1, 0.25, 100.0, 1000000.0, 1e7, 1e15, 1e16, 1e-4, 1e-5, 0.0001234, 123456.0,
              1234567.0, 9.999999, 99999.99, 3.14159265358979, -2.718281828459045, 1e100, -1e-100, 1.2345678e200,
              6.02214076e23, 1.602176634e-19, 2147483648.0, 4294967296.5, 0.3, 2.0 / 3.0, 1e300, 1e-300]
    for _ in range(60):
        values.append(rng.choice((1, -1)) * rng.randrange(1, 10 ** rng.randrange(1, 9)) * 10.0 ** rng.randrange(-30, 30))
    return values


# the precision stays at 12 significant digits at most: PL500 makes the digits with floating arithmetic (doc/libc.md)
FP_FORMATS = ["%e", "%E", "%.0e", "%.3e", "%.10e", "%12.4e|", "%-14.2e|", "%+e", "% .3e", "%#.0e", "%014.3e", "%g",
              "%G", "%.1g", "%.3g", "%.10g", "%#g", "%12g|", "%-10g|", "%+g", "%010.4g", "%#.3G"]
F_FORMATS = ["%f", "%.0f", "%.1f", "%.3f", "%.9f", "%12.4f|", "%-12.2f|", "%+f", "% .2f", "%#.0f", "%012.3f", "%F"]


def tie(value, fmt):
    """is the value exactly half way at the precision of fmt?  Then the hosts's rounding to even differs by design."""
    from decimal import Decimal
    spec = fmt[fmt.index("%") + 1:].rstrip("|")
    conv = spec[-1].lower()
    prec = int(spec.split(".")[1][:-1]) if "." in spec else 6
    d = Decimal(value).copy_abs()
    if not d:
        return False
    if conv == "f":
        scaled = d.scaleb(prec)
    else:
        digits = prec + 1 if conv == "e" else max(prec, 1)
        scaled = d.scaleb(digits - 1 - d.adjusted())
    frac = scaled - int(scaled)
    return abs(frac - Decimal("0.5")) < Decimal("1e-3")


def float_cases():
    cases = []
    for v in doubles():
        for f in FP_FORMATS:
            if not tie(v, f):
                cases.append((f, "%r" % v))
        if abs(v) < 1e10:           # %f of larger numbers shows digits beyond those of the generator
            for f in F_FORMATS:
                if not tie(v, f) and (abs(v) < 1e5 or ".9" not in f):
                    cases.append((f, "%r" % v))
    cases += [("%*.*f|", "%d, %d, %s" % (w, p, v)) for w in (0, 10, -10) for p in (0, 2, 5) for v in ("3.275e1", "-7.0625")]
    cases += [("%5.2f %d %g %s %ld %.2e", "1.5, 7, 0.5, \"x\", 100000L, -12.75")]
    return cases


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


def compare(lib, tmp_path, cases, name):
    files = program(cases)
    # the host gets one file
    body = [files["m%d.c" % k] for k in range(len(files) - 1)]
    one = "#include <stdio.h>\n#include <string.h>\nchar b[900];\nint n;\n" + "".join(
        t.split("extern int n;\n", 1)[1] for t in body) + files["main.c"][files["main.c"].index("int\nmain"):]
    want = libcutil.host(one, tmp_path / "host").splitlines()
    path = lib.program(name, files, opt=False)
    got = libcutil.output(path, tmp_path, timeout=200).splitlines()
    wrong = ["%r %s: got %s, want %s" % (cases[k][0], cases[k][1], a, b)
             for k, (a, b) in enumerate(zip(got, want)) if a != b]
    assert not wrong and len(got) == len(want), (len(wrong), len(got), len(want), wrong[:25])


def test_integers(lib, tmp_path):
    cases = integer_cases()
    assert len(cases) > 700
    compare(lib, tmp_path, cases, "intf")


@pytest.mark.parametrize("part", range(4))
def test_floating(lib, tmp_path, part):
    cases = float_cases()
    n = (len(cases) + 3) // 4
    compare(lib, tmp_path, cases[part * n:(part + 1) * n], "fp%d" % part)


# what PL500's vfprintf and its conversions do differently (doc/libc.md, "printf"), and what 16-bit int means
BY_DESIGN = [
    ('"%x %u %o", -1, -1, -1', "ffff 65535 177777"),
    ('"%lx %lu", -1L, -1L', "ffffffff 4294967295"),
    ('"%d %ld", 32767 + 1, 65536L * 32768L', "-32768 -2147483648"),
    ('"%p %p", (char *)0, (char *)0x1234', "0 011064"),
    ('"%d %d", snprintf((char *)0, 0, "abc"), vsnprintf_zero()', "-1 -1"),
    ('"%.0f %.0f %.0f %.1f", 0.5, 2.5, -1.5, 0.25', "1 3 -2 0.3"),
    ('"%f %g", -0.0, -0.0', "0.000000 0"),
    ('"%.20s|", (char *)0 + 0 == 0 ? "null" : "x"', "null|"),
    ('"%O %U %D", 8L, 9L, 10L', "10 9 10"),
    ('"%y|%k"', "y|k"),
    ('"%a %A %.2a", 1.0, -2.5, 3.0', "0x1p+0 -0X1.4P+1 0x1.80p+1"),
    ('"%.3e %.3e", 1.7976931348623157e308, 2.2250738585072014e-308', "1.798e+308 2.225e-308"),
    ('"%g %g", 1.5e-308, 1.5e308', "0 1.5e+308"),
]


def test_by_design(lib, tmp_path):
    source = "#include <stdio.h>\n#include <stdarg.h>\nint vsnprintf_zero() { return vsnprintf((char *)0, 0, \"x\", (va_list)0); }\nint\nmain()\n{\n" + "".join(
        'printf(%s);\nputchar(10);\n' % args for args, _ in BY_DESIGN) + "return (0);\n}\n"
    path = lib.program("design", {"design.c": source}, opt=False)
    got = libcutil.output(path, tmp_path).splitlines()
    wrong = [(a, g, w) for (a, w), g in zip(BY_DESIGN, got) if g != w]
    assert not wrong and len(got) == len(BY_DESIGN), (wrong, got)


SNPRINTF = r'''
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
char b[64];
void
v(char *fmt, ...)
{
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(b, 10, fmt, ap);
	va_end(ap);
	printf("%d [%s]\n", n, b);
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	printf("\n");
	va_start(ap, fmt);
	vfprintf(stdout, fmt, ap);
	va_end(ap);
	va_start(ap, fmt);
	n = vsprintf(b, fmt, ap);
	va_end(ap);
	printf("\n%d [%s]\n", n, b);
}
int
main()
{
	int i, n;

	for (i = 1; i <= 12; i++) {
		memset(b, '#', sizeof b);
		b[63] = 0;
		n = snprintf(b, i, "ab%dcd%s", 1234, "efg");
		printf("%d %d [%s]\n", i, n, b);
	}
	v("%d-%ld-%s-%c-%x", 42, 1234567L, "str", 'q', 255);
	v("%5.2f|%s", 3.5, "long enough to be cut off");
	fprintf(stdout, "%d %s\n", 5, "fprintf");
	fprintf(stderr, "%d\n", 6);
	return (0);
}
'''


def test_snprintf_and_v_forms(lib, tmp_path):
    want = libcutil.host(SNPRINTF.replace("vsnprintf(b, 10", "vsnprintf(b, 10"), tmp_path / "host")
    path = lib.program("snp", {"snp.c": SNPRINTF}, opt=False)
    got = libcutil.output(path, tmp_path)
    # stderr comes unbuffered, so it is taken out of the comparison of the order
    libcutil.same(got.replace("6\n", "", 1), want)


SCANF = r'''
#include <stdio.h>
int
main()
{
	static char *in[] = { "12 -34 +56", "  0x1f 017 19", "100000 -200000 3999", "abc def", "a,b;c", "3.5 -1e3 2.25e-2",
	    "xyz123", "[abc]def", "7 8", "", "  ", "-", "+x", "123456789", "1.5.5" };
	int i, a, b, c, n, m;
	long la, lb, lc;
	char s[40], t[40], ch, ch2;
	short h;
	unsigned u;
	float f, g;
	double d;

	for (i = 0; i < sizeof in / sizeof in[0]; i++) {
		a = b = c = -7; la = lb = lc = -7; s[0] = t[0] = 0; ch = ch2 = '?'; h = -7; u = 7; f = g = -7; d = -7; n = m = -1;
		n = sscanf(in[i], "%d %d %d", &a, &b, &c);
		printf("d %d: %d %d %d %d\n", i, n, a, b, c);
		n = sscanf(in[i], "%i %i %i", &a, &b, &c);
		printf("i %d: %d %d %d %d\n", i, n, a, b, c);
		n = sscanf(in[i], "%ld %ld %ld", &la, &lb, &lc);
		printf("ld %d: %d %ld %ld %ld\n", i, n, la, lb, lc);
		n = sscanf(in[i], "%lx %lo", &la, &lb);
		printf("x %d: %d %ld %ld\n", i, n, la, lb);
		n = sscanf(in[i], "%s %s", s, t);
		printf("s %d: %d [%s] [%s]\n", i, n, s, t);
		n = sscanf(in[i], "%c%c%n", &ch, &ch2, &m);
		printf("c %d: %d %c %c %d\n", i, n, ch, ch2, m);
		n = sscanf(in[i], "%3s%n", s, &m);
		printf("w %d: %d [%s] %d\n", i, n, n > 0 ? s : "", n > 0 ? m : -1);
		n = sscanf(in[i], "%[a-z]%[^0-9]", s, t);
		printf("set %d: %d [%s] [%s]\n", i, n, n > 0 ? s : "", n > 1 ? t : "");
		n = sscanf(in[i], "%*d %d", &a);
		printf("skip %d: %d %d\n", i, n, a);
		n = sscanf(in[i], "%hd %u", &h, &u);
		printf("h %d: %d %d %u\n", i, n, h, u);
		n = sscanf(in[i], "%f %f", &f, &g);
		printf("f %d: %d %g %g\n", i, n, f, g);
		n = sscanf(in[i], "%lf", &d);
		printf("lf %d: %d %g\n", i, n, d);
		n = sscanf(in[i], "%2d,%c", &a, &ch);
		printf("fixed %d: %d %d %c\n", i, n, a, ch);
	}
	while ((n = scanf("%d %s", &a, s)) == 2)
		printf("stdin %d %s\n", a, s);
	printf("last %d\n", n);
	n = fscanf(stdin, "%d", &a);
	printf("eof %d\n", n);
	return (0);
}
'''


def test_scanf(lib, tmp_path):
    stdin = "1 one\n2 two\n30000 three\n x\n"
    want = libcutil.host(SCANF, tmp_path / "host", stdin=stdin)
    # values beyond 16 bits are cut in both; the host prints them as int of 32 bits
    path = lib.program("scf", {"scf.c": SCANF}, opt=False)
    got = libcutil.output(path, tmp_path, stdin=stdin)
    # host line: line of the guest, where int has 16 bits, long 32 and there are no hexadecimal floating numbers
    known = {"h 0: 2 12 4294967262": "h 0: 2 12 65502", "h 2: 2 -31072 4294767296": "h 2: 2 -31072 62144",
             "f 1: 2 31 17": "f 1: 1 0 -7", "lf 1: 1 31": "lf 1: 1 0", "x 13: 1 4886718345 -7": "x 13: 1 -1 -7"}
    lines, reference = got.splitlines(), want.splitlines()
    wrong = [(a, b) for a, b in zip(lines, reference) if a != known.get(b, b) and not any(
        x in b for x in ("100000", "123456789", "-200000"))]
    assert not wrong and len(lines) == len(reference), (wrong[:20], len(lines), len(reference))


# ---- counter-checks

def test_counter_char_conversion(tmp_path):
    """vfprintf that takes the first byte of the int of %c, as on the PDP-11"""
    bad = libcutil.Libc(tmp_path / "libc", edits={"stdio/vfprintf.c": [("chp = ap - 1;\n\t\t\t\tmtab = ap;",
                                                                         "chp = ap - 2;\n\t\t\t\tmtab = ap - 1;")]})
    with pytest.raises(AssertionError):
        compare(bad, tmp_path, [("%c|", "'a'")], "bad")


def test_counter_long_exponent(tmp_path):
    """pfcom that writes exponents of two digits only"""
    bad = libcutil.Libc(tmp_path / "libc", edits={"stdio/pfcom.c": [("\tif (*decpt >= 100) {", "\tif (0) {")]})
    with pytest.raises(AssertionError):
        compare(bad, tmp_path, [("%e", "1e200")], "bad")
