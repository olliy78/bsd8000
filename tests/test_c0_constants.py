"""Integer and character constants: the stage 1 c0 (with the bootstrap edits) gives what the original C text of
getnum() and getcc() in c00.c means."""
import concurrent.futures

import pytest

import c0util
import tc

INT, CHAR, LONG, UNSIGN, UNLONG = 0, 1, 6, 7, 9
MAXINT = 0o77777
VALUES = (0, 1, 32767, 32768, 65535, 65536, 0x7fffffff, 0x80000000, 0xffffffff)


def meaning(text):
    """(operator, type, value) of an integer constant after getnum(), with 32 bit long and 16 bit int"""
    digits = text.rstrip("lLuU")
    suffix = text[len(digits):].lower()
    base = 16 if digits[:2].lower() == "0x" else 8 if digits[0] == "0" else 10
    bits = int(digits, base) & 0xFFFFFFFF
    signed = bits - (1 << 32) if bits & 0x80000000 else bits
    uns, lng = "u" in suffix, "l" in suffix
    if not uns:
        if base == 10:
            if bits > MAXINT:               # (unsigned long)lcval > MAXINT
                lng = True
        elif signed < 0:
            uns = lng = True                # typ = GT_ULNG
        elif signed >> 1 > MAXINT:
            lng = True                      # typ = GT_LNG
        elif signed > MAXINT:
            uns, lng = True, False          # typ = GT_UNS, also after an "l" suffix
    elif not lng and signed >> 1 > MAXINT:
        lng = True                          # typ = GT_ULNG
    if lng:
        return c0util.LCON, UNLONG if uns else LONG, bits
    return c0util.CON, UNSIGN if uns else INT, bits & 0xFFFF


LITERALS = sorted({form % v + suffix for v in VALUES for form, suffix in
                   (("%d", ""), ("0%o", ""), ("0x%x", ""), ("%d", "L"), ("0x%x", "l"), ("%d", "u"), ("0%o", "U"),
                    ("0x%x", "UL"))})


def test_model_spot_checks():
    assert meaning("32767") == (c0util.CON, INT, 32767)
    assert meaning("32768") == (c0util.LCON, LONG, 32768)
    assert meaning("0xffff") == (c0util.CON, UNSIGN, 0xffff)
    assert meaning("0xffffffff") == (c0util.LCON, UNLONG, 0xffffffff)


def test_integer_constants(stage1, tmp_path):
    def got(k):
        return c0util.constant(stage1, str(tmp_path / str(k)), LITERALS[k])

    with concurrent.futures.ThreadPoolExecutor(tc.default_jobs()) as pool:
        results = list(pool.map(got, range(len(LITERALS))))
    wrong = {t: (r, meaning(t)) for t, r in zip(LITERALS, results) if r != meaning(t)}
    assert not wrong, wrong


CHARS = [("'a'", 97), ("'\\0'", 0), ("'\\n'", 10), ("'\\377'", 255), ("'\\200'", 128),
         # two characters: in memory order, on this big endian machine the first one is the high byte
         ("'ab'", 0x6162)]


@pytest.mark.parametrize("literal,value", CHARS)
def test_character_constants(stage1, tmp_path, literal, value):
    assert c0util.constant(stage1, str(tmp_path), literal) == (c0util.CON, INT, value)


def test_character_constants_as_the_seed_compiler(seed, tmp_path):
    """the values above are those of the seed compiler itself, whose char is unsigned (it has no two character
    constants, so those are left out)"""
    single = [(c, v) for c, v in CHARS if c != "'ab'"]
    text = 'main() { printf("%s\\n", %s); exit(0); }\n' % (" ".join(["%d"] * len(single)), ", ".join(c for c, _ in single))
    (tmp_path / "c.c").write_text(text)
    obj = tc.compile(str(tmp_path / "c.c"), str(tmp_path), seed).path
    program = tc.link([obj], str(tmp_path / "c"), seed).path
    assert tc.run_guest(program, [], str(tmp_path)) == (0, " ".join(str(v) for _, v in single) + "\n")


@pytest.mark.system
def test_character_constant_without_the_edit_is_wrong(seed, tmp_path, monkeypatch):
    """counter-check: without the getcc edit the value of 'a' is lost"""
    monkeypatch.setitem(tc.BOOTSTRAP_EDITS, "c00.c", tc.BOOTSTRAP_EDITS["c00.c"][:1])
    broken = seed.replace(c0=tc.build_c0(seed, outdir=str(tmp_path / "c0"), opt=False))
    assert c0util.constant(broken, str(tmp_path / "t"), "'a'") == (c0util.CON, INT, 0)


def test_replaced_expression(seed, tmp_path):
    """the replacement of (unsigned long)x > MAXINT, compiled by the seed tools, for values at every boundary"""
    values = sorted({v & 0xFFFFFFFF for b in (0, 0x7fff, 0x8000, 0xffff, 0x10000, 0x7fffffff, 0x80000000, 0xffff8000,
                                               0xffffffff) for v in (b - 1, b, b + 1)})
    text = "#define MAXINT 077777\nlong x[] = {%s};\n" % ",".join("0x%xL" % v for v in values)
    text += ('main() { int i; long lcval; for (i = 0; i < %d; i++) { lcval = x[i];\n'
             'printf("%%d", lcval > MAXINT || lcval < 0); } printf("\\n"); exit(0); }\n' % len(values))
    (tmp_path / "e.c").write_text(text)
    obj = tc.compile(str(tmp_path / "e.c"), str(tmp_path), seed, opt=True).path
    program = tc.link([obj], str(tmp_path / "e"), seed).path
    status, out = tc.run_guest(program, [], str(tmp_path))
    assert status == 0 and out == "".join("%d" % (v > MAXINT) for v in values) + "\n"
