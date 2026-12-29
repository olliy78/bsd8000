"""Conditions behind a byte comparison: every kind of expression must be tested in its full size (M0.5).  All values of
EXPR are true, most of them only through bits above the low byte."""
import concurrent.futures

import pytest

import c1util

pytestmark = pytest.mark.system

EXPR = [
    "g()", "h(c)", "g1(c,d)", "(*pf)()", "i", "*pi", "ai[k]", "st.w", "ps->w", "i&256", "i|0", "i^0", "~i", "-i", "i+0",
    "i-k", "i<<k0", "i>>k0", "u>>k0", "i*one", "i/one", "u/one", "u%k600", "i%k600", "l", "g2()", "l&256L", "l/oneL",
    "ul/oneL", "l*oneL", "ul%600L", "(int)l", "(i=256)", "(j=g())", "(i+=0)", "(i-=k0)", "(l+=0)", "i++", "++z", "z--",
    "(*pi)++", "(k,g())", "(c?256:0)", "(c?g():0)", "(c&&g())", "!g0()", "(unsigned)i", "(char)one", "(c=one)", "(uc=128)",
    "uc2", "(i&=256)", "(i|=0)", "(i*=one)", "(i/=one)", "(l/=oneL)", "(i<<=k0)", "h(uc2)", "dd", "gd()", "(l-=0)",
    "(l+=0L)", "(*pl+=0)", "(*pl-=0L)", "(ul+=0)", "(l|=0)", "(l<<=0)", "(c+=0)", "(l+=k0)", "(l-=one)", "(l*=one)", "l+0",
    "!z0", "(z0,l)", "-l", "~l", "l++", "--l", "*pl", "al[k]", "f2(l)", "(i=g2())", "(l=g())", "(c=l1)", "(int)(l+k0)",
    "(char)l1", "uc2>>one", "(uc2|256)", "c+255", "g()+k0", "g()&256", "(g()?256:0)", "(j=k=0,g())", "(int)dd"]
DECLARATIONS = """char c, d; unsigned char uc, uc2; int i, j, k, k0, one, *pi, ai[3], z, k600; unsigned u; long l, oneL; unsigned long ul;
double dd; struct { char b; int w; } st, *ps; int (*pf)(); long *pl, al[2], l1; int z0;
g() { return(256); } g0() { return(0); } h(a) char a; { return(256); } g1(a, b) char a, b; { return(256); } long g2() { return(256L); } double gd() { return(256.0); }
f2(a) long a; { return(a? 256: 0); }
set() { pl = &l; al[1] = 256; l1 = 1; z0 = 0; c = d = 1; uc2 = 128; i = 256; k = 1; k0 = 0; one = 1; pi = &i; ai[0] = ai[1] = ai[2] = 256; z = 256; k600 = 600; u = 256; l = 256L; oneL = 1; ul = 256L; dd = 256.0; st.w = 256; ps = &st; pf = g; }
"""
CONTEXTS = ["c == d && (%s)? 1: 0", "(c == d && !(%s))? 0: 1", "(c != d || (%s))? 1: 0", "(k0 != 0 || (%s))? 1: 0"]
PART = 25       # the assembler has a limit for the local labels of a module


def program(context, exprs):
    text = DECLARATIONS
    text += "".join("t%d() { set(); return(%s); }\n" % (n, context % e) for n, e in enumerate(exprs))
    text += "main() {\n" + "".join('\tif (t%d() != 1) printf("%d ");\n' % (n, n) for n in range(len(exprs)))
    return text + '\tprintf("end\\n");\n}\n'


@pytest.mark.parametrize("opt", [False, True], ids=["plain", "optimized"])
def test_conditions_test_the_whole_value(c1tools, tmp_path, opt):
    jobs = [(c, a) for c in range(len(CONTEXTS)) for a in range(0, len(EXPR), PART)]

    def one(job):
        context, at = job
        d = tmp_path / ("%d_%d" % job)
        d.mkdir()
        exprs = EXPR[at:at + PART]
        out = c1util.compile_and_run(c1tools, d, program(CONTEXTS[context], exprs), opt=opt).split()
        assert out and out[-1] == "end", out
        return [CONTEXTS[context] % exprs[int(n)] for n in out[:-1]]

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        wrong = [w for part in pool.map(one, jobs) for w in part]
    assert not wrong, wrong


def test_zero_is_false(c1tools, tmp_path):
    """the counterpart: the same places with a value that is false although the low byte of something before was not 0"""
    exprs = ["g0()", "i - 256", "(l -= 256)", "(l -= l)", "l1 - 1", "(l1 -= 1)", "(z0 += 0)", "(l3 += 0)", "(l3 -= 0L)", "u & 255",
             "(int)l3", "(c = z0)", "uc2 & 1", "st.w - 256", "h(c) - 256"]
    source = DECLARATIONS + "long l3;\n" + "".join("t%d() { set(); return(c == d && (%s)? 1: 0); }\n" % (n, e) for n, e in enumerate(exprs))
    source += "main() {" + "".join(' printf("%%d", t%d());' % n for n in range(len(exprs))) + ' printf("\\n"); }\n'
    assert c1util.compile_and_run(c1tools, tmp_path, source) == "0" * len(exprs) + "\n"
