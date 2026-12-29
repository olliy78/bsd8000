"""One test per rule of c2 for the Z8001: a piece of assembler text and what c2 must make of it, and the pieces where
the rule must not apply (register halves, condition codes, aliasing through pointers, unknown instructions).

"a / b" stands for two lines.  A case with expected None must come out unchanged."""
import os

import pytest

import c2util
import tc

pytestmark = pytest.mark.system

CASES = {
    # ---- a load of what the register holds already
    "load after store": ("ld _x,r2 / ld r2,_x", "ld _x,r2"),
    "same load twice": ("ld r2,_x / ld r2,_x", "ld r2,_x"),
    "load back": ("ld r3,r2 / ld r2,r3", "ld r3,r2"),
    "constant twice": ("ld r2,#%100 / ld r2,#%100", "ld r2,#%100"),
    "value through a copy": ("ld r2,_x / ld r3,r2 / ld r3,_x", "ld r2,_x / ld r3,r2"),
    "other size": ("ld r2,_x / ldb rl2,_x", None),
    "label": ("ld r2,_x / jp eq,L5 / L5: / ld r2,_x", "ld r2,_x / jr eq L5 / L5: / ld r2,_x"),
    "label in between": ("ld r2,_x / test r5 / jp eq,L5 / inc r6,#1 / L5: / ld r2,_x",
                         "ld r2,_x / test r5 / jr eq L5 / inc r6,#1 / L5: / ld r2,_x"),
    "conditional jump keeps": ("ld r2,_x / test r5 / jp eq,L5 / ld r2,_x / L5: / clr r6",
                               "ld r2,_x / test r5 / jr eq L5 / L5: / clr r6"),
    "call": ("ld r2,_x / call _g / ld r2,_x", None),
    "address register changed": ("ld r2,@r3 / inc r3,#2 / ld r2,@r3", None),
    "address is the destination": ("ld r2,@r2 / ld r2,@r2", None),
    "frame pointer changed": ("ld r2,-%10(FP) / ld FP,SP / ld r2,-%10(FP)", None),
    "relative to SP": ("ld r2,%2(SP) / ld r2,%2(SP)", None),

    # ---- pairs and byte halves
    "long load twice": ("ldl rr2,_l / ld r4,#1 / ldl rr2,_l", "ldl rr2,_l / ld r4,#1"),
    "half of the pair written": ("ldl rr2,_l / ld r3,#1 / ldl rr2,_l", None),
    "pair over a word": ("ld r5,_x / ldl rr4,_l / ld r5,_x", None),
    "pair copy stays": ("ldl rr4,rr2 / pop r2,@SP / ld r4,r5 / ld r3,r4 / sub r2,r3", None),
    "pair copy and half": ("ldl rr4,rr2 / ld r2,#1 / ldl rr4,rr2", None),
    "other byte half": ("ldb rl2,_c / xorb rh2,rh2 / ldb rl2,_c", "ldb rl2,_c / xorb rh2,rh2"),
    "byte in a word": ("ldb rl2,_c / ld r2,_x / ldb rl2,_c", None),
    "extsb": ("ldb rl2,_c / extsb r2 / ld _x,r2 / ldb rh2,_d / ldb rh2,_d",
              "ldb rl2,_c / extsb r2 / ld _x,r2 / ldb rh2,_d"),
    "exts": ("ld r2,_x / exts rr2 / ld r2,_x", None),
    "mult writes the pair": ("ld r3,_x / mult rr2,_y / ld r3,_x", None),
    "div writes the pair": ("ld r3,_x / div rr2,_y / ld r3,_x", None),
    "multl writes the quad": ("ld r2,_x / multl rq0,_y / ld r2,_x", None),
    "increment": ("ld r2,_x / inc r2,#1 / ld r2,_x", None),
    "set and res": ("ld r2,_x / set r2,#1 / ld r2,_x / res r2,#1 / ld r2,_x", None),
    "pop": ("ld r2,_x / pop r2,@SP / ld r2,_x", None),

    # ---- a register instead of memory or a constant
    "register for memory": ("ld r2,_x / add r3,_x", "ld r2,_x / add r3,r2"),
    "register for constant": ("ld r2,#%100 / add r3,#%100", "ld r2,#%100 / add r3,r2"),
    "register for memory in push": ("ld r2,_x / push @SP,_x", "ld r2,_x / push @SP,r2"),
    "register for memory in cp": ("ld r2,_x / cp r3,_x / jp eq,L5 / L5:", "ld r2,_x / cp r3,r2 / jr eq L5 / L5:"),
    "register for the first of cp": ("ld r2,_x / cp _x,#5 / jp eq,L5 / inc r6,#1 / L5:",
                                     "ld r2,_x / cp r2,#5 / jr eq L5 / inc r6,#1 / L5:"),
    "long register": ("ldl rr2,_l / addl rr4,_l", "ldl rr2,_l / addl rr4,rr2"),
    "divisor inside the dividend": ("ld r3,_x / mult rr2,_x", None),
    "shift count stays": ("ld r2,#1 / sla r3,#1 / inc r4,#1", "ld r2,#1 / sla r3,#1 / inc r4,#1"),
    "no memory to memory": ("ld r2,_x / ld _y,_x", "ld r2,_x / ld _y,r2"),

    # ---- aliasing
    "store through pointer": ("ld r2,_x / ld @r3,#1 / ld r2,_x", None),
    "store indexed": ("ld r2,_x / ld _a(r3),#1 / ld r2,_x", None),
    "pointer value and static": ("ld r2,@r3 / ld _x,#1 / ld r2,@r3", None),
    "pointer value and frame": ("ld r2,@r3 / ld -%10(FP),#1 / ld r2,@r3", None),
    "other static": ("ld r2,_x / ld _y,#1 / ld r2,_x", "ld r2,_x / ld _y,#1"),
    "static and frame": ("ld r2,-%10(FP) / ld _y,#1 / ld r2,-%10(FP)", "ld r2,-%10(FP) / ld _y,#1"),
    "part of a long static": ("ldl rr2,_x / ld _x+%2,r4 / ldl rr2,_x", None),
    "long over a static": ("ld r2,_x+%2 / ldl _x,rr4 / ld r2,_x+%2", None),
    "part of a long in the frame": ("ldl rr2,-%10(FP) / ld -%E(FP),r4 / ldl rr2,-%10(FP)", None),
    "neighbour in the frame": ("ld r2,-%10(FP) / ld -%E(FP),r4 / ld r2,-%10(FP)",
                               "ld r2,-%10(FP) / ld -%E(FP),r4"),
    "byte of a word": ("ld r2,_x / ldb _x+%1,rl4 / ld r2,_x", None),
    "push and frame": ("ld r2,-%10(FP) / push @SP,r4 / ld r2,-%10(FP)", None),
    "clr through pointer": ("ld r2,_x / clr @r3 / ld r2,_x", None),
    "inc of memory": ("ld r2,_x / inc _x,#1 / ld r2,_x", None),

    # ---- unknown instructions make c2 forget
    "block move": ("ld r2,_x / ldir @r3,@r4,r5 / ld r2,_x", None),
    "exchange": ("ld r2,_x / ex r2,r3 / ld r2,_x", None),
    "system call": ("ld r2,_x / sc #1 / ld r2,_x", None),
    "floating point": ("ld r2,_x / fldd f0,@r3 / ld r2,_x", None),
    "two statements on a line": ("ld r2,_x / ld r3,#1;ld r2,#2 / ld r2,_x", None),
    "unknown register spelling": ("ld r2,_x / ld R2,#1 / ld r2,_x", None),
    "comment and register name": ("ld r2,_x / ~i:=r13 / ! x: y / ld r2,_x", "ld r2,_x / ~i:=r13 / ! x: y"),

    # ---- clr, and SP
    "clr for zero": ("ld r2,#0 / ld _x,#%0", "clr r2 / clr _x"),
    "clrb for zero": ("ldb rl2,#0", "clrb rl2"),
    "no clrl": ("ldl rr2,#0", None),
    "push into a freed word": ("inc SP,#%4 / push @SP,r2", "inc SP,#%2 / ld @SP,r2"),
    "push into the freed word": ("inc SP,#2 / push @SP,#%10", "ld @SP,#%10"),
    "push long": ("inc SP,#%6 / pushl @SP,rr2", "inc SP,#%2 / ldl @SP,rr2"),
    "push of memory": ("inc SP,#%4 / push @SP,_x", None),
    "push of long constant": ("inc SP,#%4 / pushl @SP,#1", None),
    "push relative to SP": ("inc SP,#%4 / push @SP,SP", None),
    "push with flags used": ("inc SP,#%4 / push @SP,r2 / jp eq,L5 / inc r6,#1 / L5:",
                             "inc SP,#%4 / push @SP,r2 / jr eq L5 / inc r6,#1 / L5:"),

    # ---- condition codes
    "test after add": ("add r2,#1 / test r2 / jp eq,L5 / inc r6,#1 / L5:",
                       "add r2,#1 / jr eq L5 / inc r6,#1 / L5:"),
    "test after add and load": ("add r2,#1 / ld _y,r2 / test r2 / jp mi,L5 / inc r6,#1 / L5:",
                                "add r2,#1 / ld _y,r2 / jr mi L5 / inc r6,#1 / L5:"),
    "test needed for greater": ("add r2,#1 / test r2 / jp gt,L5 / inc r6,#1 / L5:",
                                "add r2,#1 / test r2 / jr gt L5 / inc r6,#1 / L5:"),
    "test needed at the target": ("add r2,#1 / test r2 / jp eq,L5 / inc r6,#1 / L5: / jp ge,L6 / inc r7,#1 / L6:",
                                  "add r2,#1 / test r2 / jr eq L5 / inc r6,#1 / L5: / jr ge L6 / inc r7,#1 / L6:"),
    "load sets no flags": ("ld r2,_x / test r2 / jp eq,L5 / inc r6,#1 / L5:",
                           "ld r2,_x / test r2 / jr eq L5 / inc r6,#1 / L5:"),
    "other flags in between": ("add r2,#1 / sub r3,#1 / test r2 / jp eq,L5 / inc r6,#1 / L5:",
                               "add r2,#1 / sub r3,#1 / test r2 / jr eq L5 / inc r6,#1 / L5:"),
    "tested value changed": ("add r2,#1 / ld r2,_x / test r2 / jp eq,L5 / inc r6,#1 / L5:",
                             "add r2,#1 / ld r2,_x / test r2 / jr eq L5 / inc r6,#1 / L5:"),
    "byte flags": ("andb rl2,#1 / testb rl2 / jp ne,L5 / inc r6,#1 / L5:",
                   "andb rl2,#1 / jr ne L5 / inc r6,#1 / L5:"),
    "word after byte": ("addb rl2,#1 / test r2 / jp ne,L5 / inc r6,#1 / L5:",
                        "addb rl2,#1 / test r2 / jr ne L5 / inc r6,#1 / L5:"),
    "mult sets other flags": ("mult rr2,_y / test r3 / jp eq,L5 / inc r6,#1 / L5:",
                              "mult rr2,_y / test r3 / jr eq L5 / inc r6,#1 / L5:"),

    # ---- compares of constants
    "branch taken": ("ld r2,#5 / cp r2,#5 / jp eq,L5 / inc r6,#1 / L5:", "ld r2,#5"),
    "branch not taken": ("ld r2,#5 / cp r2,#6 / jp eq,L5 / inc r6,#1 / L5:", "ld r2,#5 / inc r6,#1"),
    "signed compare": ("ld r2,#-%1 / cp r2,#1 / jp lt,L5 / inc r6,#1 / L5:", "ld r2,#-%1"),
    "unsigned less": ("ld r2,#-%1 / cp r2,#1 / jp c,L5 / inc r6,#1 / L5:", "ld r2,#-%1 / inc r6,#1"),
    "unsigned greater": ("ld r2,#-%1 / cp r2,#1 / jp ugt,L5 / inc r6,#1 / L5:", "ld r2,#-%1"),
    "flags used twice": ("ld r2,#5 / cp r2,#6 / jp eq,L5 / jp lt,L6 / inc r6,#1 / L5: / inc r7,#1 / L6:",
                         "ld r2,#5 / cp r2,#6 / jr eq L5 / jr lt L6 / inc r6,#1 / L5: / inc r7,#1 / L6:"),
    "unknown value": ("cp r2,#6 / jp eq,L5 / inc r6,#1 / L5:", "cp r2,#6 / jr eq L5 / inc r6,#1 / L5:"),

    # ---- jumps
    "jump to jump": ("test r2 / jp eq,L5 / inc r6,#1 / jp cret / L5: / jp L6 / inc r7,#1 / L6: / inc r8,#1",
                     "test r2 / jr eq L6 / inc r6,#1 / jp cret / L6: / inc r8,#1"),
    "code after a jump": ("jp cret / inc r6,#1 / add r2,#1 / L5:", "jp cret"),
    "asm jump is kept": ("jr $+4 / inc r6,#1", None),
    "branch over a jump": ("test r2 / jp eq,L5 / jp L6 / L5: / inc r6,#1 / L6:",
                           "test r2 / jr ne L6 / inc r6,#1 / L6:"),
    "label named in an operand": ("ld r2,L5(r1) / jp @r2 / $DATA / L5: / WV L6 / L6: / clr r2", None),
    "label of data": ("ld r2,#L5 / $DATA / L5: / BV %1 / $CODE / clr r3", "ld r2,#L5 / $DATA / L5: / BV %1 / $CODE / clr r3"),
    "count down": ("L5: / inc r6,#1 / dec r13,#1 / jp ne,L5 / clr r2", "L5: / inc r6,#1 / djnz r13,L5 / clr r2"),
    "count down by two": ("L5: / inc r6,#1 / dec r13,#2 / jp ne,L5 / clr r2",
                          "L5: / inc r6,#1 / dec r13,#2 / jr ne L5 / clr r2"),
    "count down with flags used": ("L5: / inc r6,#1 / dec r13,#1 / jp ne,L5 / jp mi,L6 / clr r2 / L6:",
                                   "L5: / inc r6,#1 / dec r13,#1 / jr ne L5 / jr mi L6 / clr r2 / L6:"),

    # ---- as PL500: c2 knows no volatile
    "wait for a device": ("ld r2,#%FF00 / L5: / test @r2 / jp eq,L5 / clr r3",
                          "ld r2,#%FF00 / L5: / test @r2 / jr eq L5 / clr r3"),
    "second read of a pointer is dropped": ("ld r3,@r2 / ld r3,@r2", "ld r3,@r2"),
}


def check(c2, directory, name):
    text, expected = CASES[name]
    source = c2util.asm(text)
    got = c2util.body(c2, directory, source)
    want = source if expected is None else c2util.asm(expected)
    return got, want


def lines(text):
    """labels get new numbers never, so the texts compare as they are; "a b" as "a\\tb" """
    return [l.replace("\t", " ").strip() for l in text.split("\n") if l.strip()]


@pytest.fixture(scope="session")
def c2(c1tools):
    return c1tools.c2


@pytest.mark.parametrize("name", list(CASES))
def test_rule(c2, tmp_path, name):
    got, want = check(c2, tmp_path, name)
    assert lines(got) == lines(want)


def filler(n):
    return " / ".join("add r2,_x(r3)" if i % 2 else "add r3,_y(r2)" for i in range(n))


@pytest.mark.parametrize("n, short", [(50, True), (58, True), (62, False), (70, False)])
def test_jr_only_in_range(c2, tmp_path, n, short):
    """the instructions of filler() have 4 bytes; jr reaches 254 bytes back and 256 forward"""
    for source in ("L5: / %s / test r2 / jp eq,L5" % filler(n), "test r2 / jp eq,L5 / %s / L5:" % filler(n)):
        out = c2util.body(c2, tmp_path, c2util.asm(source))
        assert ("jr\teq" in out) == short and ("jp\teq" in out) != short


@pytest.mark.parametrize("source", [
    "L5: / jp L5",
    "L5: / jp L6 / L6: / jp L7 / L7: / jp L5",
    "test r2 / jp eq,L5 / L5: / jp L6 / L6: / jp L5",
    "L5: / test r2 / jp eq,L6 / jp L5 / L6: / jp eq,L5 / jp L6",
    "jp L99",
])
def test_loops_of_jumps_end(c2, tmp_path, source):
    c2util.body(c2, tmp_path, c2util.asm(source))


@pytest.mark.parametrize("text", [
    "", "\n", "no newline", "ld r2,_x", "x" * 300 + "\n", ":\n:\n", "end\nend\n", "jp\n", "jp L\nld\n", "test\n",
    "L5:\nL5:\njp L5\n", "ld ,\nld r2,\nld r2,,\n", "add\n", "push\npush @SP\n",
])
def test_nonsense_ends(c2, tmp_path, text):
    c2util.run(c2, tmp_path, text)


def test_statistics(c2, tmp_path):
    """-n as PL500: the numbers on stderr"""
    _, messages = c2util.run(c2, tmp_path, c2util.HEAD + "ld r2,_x\nld r2,_x\n" + c2util.TAIL, args=["-n"])
    assert "1 redundant moves" in messages and "iterations" in messages
    _, messages = c2util.run(c2, tmp_path, c2util.HEAD + c2util.TAIL)
    assert messages == ""


# ---- counter-checks: a c2 with one deliberate fault must be noticed

FAULTS = {
    "pair liveness": ("z8001/c21.c", "mhi = mlo = 3 << 2*(i-16);", "mhi = mlo = 1 << 2*(i-16);",
                      ("half of the pair written", "mult writes the pair")),
    "flags": ("c2.h", "#define	CCZS	((1<<JEQ) | (1<<JNE) | (1<<JPL) | (1<<JMI))", "#define	CCZS	07777",
              ("test needed for greater",)),
    "aliasing": ("z8001/c21.c", "if (d->mcl==MIND || d->mcl==MUNK || v->mcl==MIND || v->mcl==MUNK",
                 "if (d->mcl==MUNK || v->mcl==MUNK", ("store through pointer", "pointer value and static")),
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_faults_are_noticed(seed, tmp_path, fault):
    path, old, new, names = FAULTS[fault]
    broken = tc.build_c2(seed, str(tmp_path / "c2"), edits={path: [(old, new)]})
    for name in names:
        got, want = check(broken, tmp_path / name.replace(" ", "_"), name)
        assert lines(got) != lines(want), name
