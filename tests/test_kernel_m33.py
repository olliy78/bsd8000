"""Frame layout, message format and boot contract of the machine dependent kernel (plan M3.3): the headers, the
assembler sources and design/memory.json say the same."""
import json
import os
import re

import env

SYS = os.path.join(env.ROOT, "usr", "src", "sys")


def read(*path):
    with open(os.path.join(*path), encoding="latin-1") as f:
        return f.read()


def defines(name):
    return {n: int(v, 0) if not v.startswith("%") else int(v[1:], 16)
            for n, v in re.findall(r"^#define\s+(\w+)\s+(%?[0-9A-Fa-fx]+)\b", read(SYS, "z8001", name), re.M)}


def fields(header, struct):
    """-> [(name, words)] of a struct of int and char fields"""
    body = re.search(r"struct\s+%s\s*\{(.*?)\n\};" % struct, read(SYS, "z8001", header), re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    out = []
    for kind, name, size in re.findall(r"(\w+)\s+\*?(\w+)(?:\[(\d+)\])?;", body):
        out.append((name, (1 if kind == "char" else 2) * int(size or 1)))
    return out


def test_trap_frame():
    reg = defines("reg.h")
    assert [reg["R%d" % n] for n in range(15)] == list(range(15))
    assert [reg[n] for n in ("SP", "IDENT_", "RPS", "PCSEG", "PC", "NREGS")] == [15, 16, 17, 18, 19, 20]
    frame = fields("frame.h", "trapframe")
    assert frame == [("tf_r", 30), ("tf_sp", 2), ("tf_ident", 2), ("tf_fcw", 2), ("tf_pcseg", 2), ("tf_pc", 2)]
    assert sum(size for _, size in frame) == 2 * reg["NREGS"]
    trap = read(SYS, "z8001", "mch_trap.s")
    # the fast path of sc #255 builds no frame: it saves r1 to r12 and takes them away on both of its ways out
    head, rest = trap.split("\n_tsc:\n")
    fast, rest = rest.split("\ntsc1:\n")
    assert re.findall(r"(sub|add)\s+r15,#(\d+)", fast) == [("sub", "24"), ("add", "24"), ("add", "24")]
    trap = head + rest
    # r0 to r14 below the word of the stack pointer: the entry makes 16 words, the exit takes them away
    assert re.findall(r"sub\s+r15,#(\d+)", trap) == ["32"] * 7
    assert re.search(r"ld\s+%1E\(r15\),r0", trap) and 0x1E == 2 * reg["SP"]
    assert re.search(r"add\s+r15,#32", trap)
    kinds = [m for m in re.findall(r"ld\s+r2,#(K_\w+)", trap)]
    assert [reg[k] for k in kinds] == list(range(7))


def test_message_format():
    assert fields("mbx.h", "mbx") == [("mb_cmd", 1), ("mb_unit", 1), ("mb_dir", 1), ("mb_stat", 1),
                                      ("mb_seg", 2), ("mb_addr", 2), ("mb_cnt", 2), ("mb_blkh", 2), ("mb_blk", 2)]   # the U880 reads the block at 12
    mbx = defines("mbx.h")
    # the fixed area below 0400: word 0006, two messages and the buffers, without overlap
    scb = read(SYS, "z8001", "scb.s")
    assert "$REL $+1024" in scb and mbx["MB_PTR"] == 6
    places = [(mbx["MB_PTR"], 2), (mbx["MB_CNMSG"], 16), (mbx["MB_PUTMSG"], 16), (mbx["MB_CNOBUF"], mbx["CNBUFSZ"]),
              (mbx["MB_PUTBUF"], 4), (mbx["MB_M8KC"], 40)]
    assert all(a + n <= b for (a, n), (b, _) in zip(places, places[1:])) and sum(places[-1]) <= 0x400
    assert mbx["MB_CNMSG"] >= int(next(d for d in json.loads(read(env.ROOT, "design", "memory.json"))["data"]
                                       if d["name"] == "mailboxes")["from"], 16)
    assert mbx["CNBUFSZ"] == 64
    assert (mbx["MB_TTY"], mbx["MB_POLL"], mbx["MB_WRITE"]) == (4, 0x80, 1)
    assert (mbx["V_CLOCK"], mbx["V_KEY"]) == (2, 0x22)


def test_boot_contract():
    boot, mm = defines("bootcon.h"), defines("memmap.h")
    design = json.loads(read(env.ROOT, "design", "memory.json"))
    text = next(p for p in design["physical"] if p["name"] == "kernel text")
    loader = next(p for p in design["physical"] if p["name"] == "loader table")
    assert boot["BC_TEXTPAGE"] * mm["MM_PAGE"] == int(text["from"], 16)
    assert boot["BC_DATAPAGES"] * mm["MM_PAGE"] == mm["MM_SEG5"] == boot["BC_BSSEND"]
    # the header lies above the loader table of M8KBOOT and above the boot program's home
    assert boot["BC_HOME"] == mm["MM_SEG5"] and boot["BC_HEADER"] >= int(loader["to"], 16)
    assert boot["BC_LATCH"] == 0xC7 and boot["BC_MAPON"] == 0x50
    # the start code takes exactly the registers of the contract
    start = read(SYS, "z8001", "mch_start.s")
    assert re.findall(r"ld\s+_(boot\w+),(r\d)", start) == [("bootfree", "r2"), ("bootpages", "r3"),
                                                           ("bootdev", "r4"), ("bootupage", "r5")]


def test_interrupt_levels():
    """level n is latch n (bits 0 to 2) in segment mode 2; level 0 alone enables the vectored interrupt"""
    xxx = read(SYS, "z8001", "mch_xxx.s")
    found = dict(re.findall(r"^(_\w+):\n\tdi\tvi\n\tld\tr2,_cpulvl\n\tld\t_cpulvl,#(\d)\n\tld\tr1,#%C\d",
                            xxx, re.M))
    assert {k: int(v) for k, v in found.items()} == {
        "__splsoftclock": 1, "__splnet": 2, "_splbio": 5, "_spltty": 5, "_splclock": 6, "_splhigh": 7,
        "__splhigh": 7}
    assert all(int(v) == int(re.search(r"%s:\n(?:\t.*\n){3}\tld\tr1,#%%C(\d)" % k, xxx).group(1))
               for k, v in found.items())
