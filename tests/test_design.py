"""The design of the machine dependent part (doc/design.md, M2): the list of functions is complete, the memory map has no
overlaps, the sizes of the compiler fit into it."""
import json
import os
import re

import pytest

import env

PDP = os.path.join(env.ROOT, "usr", "src", "sys", "pdp")
LIST = os.path.join(env.ROOT, "design", "pdp_functions.txt")
MAP = os.path.join(env.ROOT, "design", "memory.json")


def functions():
    """{(file, function)} of sys/pdp: C functions and the entries of the assembler files, without the network files"""
    out = set()
    for name in sorted(os.listdir(PDP)):
        with open(os.path.join(PDP, name), encoding="latin-1") as f:
            text = f.read()
        if name.endswith(".c"):
            out |= {(name, m) for m in re.findall(r"(?m)^([A-Za-z_]\w*)\([^;{]*\)?\s*$", text)}
        elif name.endswith(".s") and not name.startswith("net_"):
            out |= {(name, m) for m in re.findall(r"(?m)^(?:AS)?ENTRY\((\w+)\)", text)}
    return out


def decisions(text):
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, function, decision = line.split()[:3]
            assert (name, function) not in out, "twice: " + line
            assert decision in ("keep", "rewrite", "drop", "net"), line
            out[name, function] = decision
    return out


def check_list(text):
    listed, real = set(decisions(text)), functions()
    assert not real - listed, "not decided: %s" % sorted(real - listed)
    assert not listed - real, "not in sys/pdp: %s" % sorted(listed - real)


def test_every_function_is_decided():
    with open(LIST, encoding="ascii") as f:
        text = f.read()
    assert len(functions()) > 100
    check_list(text)
    with pytest.raises(AssertionError, match="not decided.*sendsig"):
        check_list(re.sub(r"(?m)^machdep.c sendsig.*\n", "", text))
    with pytest.raises(AssertionError, match="not in sys/pdp.*nothing"):
        check_list(text + "trap.c nothing keep\n")


def check_ranges(entries, low, high):
    """the entries lie in order between low and high without overlap or gap"""
    at = low
    for e in entries:
        a, b = int(e["from"], 16), int(e["to"], 16)
        assert a == at, "gap or overlap at %s" % e["name"]
        assert a < b
        at = b
    assert at == high, "ends at %X" % at


def check_map(m):
    page = m["page"]
    check_ranges(m["data"], 0, 0x10000)
    check_ranges(m["u_page"], 0xF000, 0x10000)
    for e in m["data"][2:]:
        assert int(e["to"], 16) % page == 0, "not a page: " + e["name"]
    at = 0
    for name, a, b in m["text"]:
        assert a == at and b > a, name
        at = b
    assert at == 16
    kernel = m["kernel_segments"]
    assert kernel[0] == 0 and not set(kernel) & {1, 2, 3, 4} and all(str(s) in m["segments"] for s in kernel)
    base, overlay = m["text"][0][2], m["text"][1][2] - m["text"][1][1]
    phys = {e["name"]: e for e in m["physical"]}
    size = int(phys["kernel text"]["to"], 16) - int(phys["kernel text"]["from"], 16)
    assert size == (base + overlay * (len(kernel) - 1)) * page, "kernel text"
    last = 0
    for e in m["physical"]:
        assert int(e["from"], 16) >= last, "overlap: " + e["name"]
        if e["to"] != "end":
            last = int(e["to"], 16)


def load():
    with open(MAP, encoding="ascii") as f:
        return json.load(f)


def test_memory_map():
    check_map(load())
    bad = load()
    bad["data"][3]["from"] = "A000"
    with pytest.raises(AssertionError, match="gap or overlap at window 5"):
        check_map(bad)
    bad = load()
    bad["kernel_segments"].append(8)
    bad["segments"]["8"] = "kernel overlay 4"
    with pytest.raises(AssertionError, match="kernel text"):
        check_map(bad)
