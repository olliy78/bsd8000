"""Every mnemonic of the assembler's table with every addressing mode its operand masks allow: the new as takes and
rejects the same lines as the seed as, and writes the same bytes."""
import itertools
import os
import random
import re

import pytest

import aout
import asutil
import objconv
import tc
from asutil import assemble, function, module

pytestmark = pytest.mark.system

TABLE = os.path.join(tc.SRC, "bin", "as", "z8001", "as_tabd.h")

# operand texts for each bit of the masks; {n} is the line, whose label is L{n}
POOL = {
    0x1: ["_x(r3)", "%1234(r5)", "L{n}(r4)"],
    0x2: ["_x", "_x+4", "L{n}"],
    0x4: ["@r2", "@r13", "@rr4"],
    0x8: ["r2", "r15", "rr4", "rq8", "rl3", "rh5"],
    0x10: ["#5", "#-3", "#0", "#%1234", "#%12345678", "#_x"],
    0x20: ["L{n}", "_x"],
    0x40: ["eq", "ne", "ugt", "z", "c"],
    0x100: ["vi", "nvi"],
    0x200: ["r2(r3)", "rr4(r6)"],
    0x400: ["r2(#4)", "r7(#%100)"],
    0x800: ["z", "c", "s", "p", "v"],
    0x1000: ["rz", "rm"],
    0x2000: ["fcw", "flags", "refresh", "nsp"],
    0x4000: ["f1", "f7"],
}


def table():
    """-> [(mnemonic, [operand mask])], the entries named "#" under the name before them"""
    with open(TABLE) as f:
        entries = re.findall(r'\{ "([^"\\]*)(?:\\0)?", \{ ([^}]*) \} \}', f.read())
    out, name = [], None
    for n, words in entries:
        w = [int(x, 16) for x in words.split(",")]
        name = name if n == "#" else n
        if n:
            out.append((name, w[1:1 + (w[0] & 0xff)]))
    return out


def lines():
    """-> [(mnemonic, operand text)]"""
    rnd = random.Random(8001)
    out = []
    for name, masks in table():
        choices = []
        for mask in masks:
            operands = []
            for bit, pool in POOL.items():
                if mask & bit:
                    operands += pool
            choices.append(operands)
        combos = list(itertools.product(*choices))
        if len(combos) > 80:
            combos = rnd.sample(combos, 80)
        for c in combos:
            if not broken_in_the_seed_as(name, c):
                out.append((name, ",".join(c)))
    return out


def broken_in_the_seed_as(name, operands):
    """ldm to an address: the MUTOS as leaves out the address word and writes a broken object (test_ldm_to_memory)"""
    return name == "LDM" and not operands[0].startswith(("r", "@"))


def text(cases, keep):
    """one line for each case of `keep`, an empty line for the others, so that the line numbers stay"""
    body = "".join("L%d:\t%s\t%s\n" % (n, cases[n][0].lower() if n % 2 else cases[n][0], cases[n][1].format(n=n))
                   if n in keep else "\n" for n in range(len(cases)))
    head = module(body="G\t_main\tPR\n~~main:\nE\n").split("end c_")[0]
    return head + body + "end _main\n" + asutil.TAIL, head.count("\n")


def rejected(run, first):
    """the cases whose lines the messages of either assembler name"""
    numbers = re.findall(r"line: (\d+)\.|^[a-z<] (\d+)\t", run.output, re.M)
    return {int(a or b) - first - 1 for a, b in numbers}


def assemble_accepted(program, directory, cases):
    """assemble the cases, take out the rejected lines and repeat -> (rejected cases, object)"""
    keep = set(range(len(cases)))
    for round_ in range(30):
        source, first = text(cases, keep)
        r = assemble(program, os.path.join(str(directory), str(round_)), source, timeout=600)
        if r.status == 0:
            return set(range(len(cases))) - keep, r.read("a.o")
        bad = rejected(r, first) & keep
        assert bad, r.output[-3000:]
        keep -= bad
    raise AssertionError("still errors: " + r.output[-3000:])


def test_table_is_read_completely():
    t = table()
    assert len(t) == 300 and ("LD", [0x8, 0x1f]) not in t[:1]
    assert {n for n, _ in t} >= {"CALL", "LD", "LDL", "ADD", "JP", "JR", "DJNZ", "LDM", "SETFLG", "CPSIRB", "TSET"}


def compare_table(seed_as, new_as, directory, cases):
    """-> the object; fails when the assemblers differ"""
    seed_bad, seed_obj = assemble_accepted(seed_as, os.path.join(str(directory), "seed"), cases)
    new_bad, new_obj = assemble_accepted(new_as, os.path.join(str(directory), "new"), cases)
    assert sorted(new_bad) == sorted(seed_bad), [cases[k] for k in sorted(new_bad ^ seed_bad)][:20]
    difference = asutil.compare(objconv.convert_object(seed_obj), new_obj)
    assert difference is None, difference
    return seed_bad, new_obj


def test_every_mnemonic_and_mode(seedtools, newas, tmp_path):
    cases = lines()
    # in parts: all cases in one file would be more than 64 KB of code and more symbols than both hold
    step = 600
    bad, accepted, pcrel = set(), set(), 0
    for start in range(0, len(cases), step):
        part = cases[start:start + step]
        refused, obj = compare_table(seedtools.as_, newas, tmp_path / str(start), part)
        accepted |= {part[k][0] for k in range(len(part)) if k not in refused}
        o = aout.read(obj)
        pcrel += sum(w & aout.R_PCREL for w in o.trel)
    missing = sorted({n for n, _ in table()} - accepted)
    print("cases", len(cases), "mnemonics without an accepted form:", missing)
    assert missing == WITHOUT_FORM
    assert len(cases) > 1500


@pytest.mark.parametrize("address, opcode", [("_x", 0x5c09), ("_x+4", 0x5c09), ("_x(r3)", 0x5c39)])
def test_ldm_to_memory(newas, tmp_path, address, opcode):
    """the one deviation in the code bytes: opcode, registers and the address, each instruction"""
    body = "".join("ldm\t%s,r2,#3\n" % address for _ in range(30))
    o = asutil.ok(assemble(newas, tmp_path, module("X\t_x\tW\n", body=function("_main", body))))
    offset = 4 if address.endswith("+4") else 0
    assert aout.words(o.text) == [opcode, 0x0202, offset] * 30
    number = [s.name for s in o.symbols].index("_x")
    assert o.trel == [0, 0, aout.reloc(aout.R_EXT, number)] * 30


# mnemonics of the table that no operand of the pool makes either assembler accept
WITHOUT_FORM = []
