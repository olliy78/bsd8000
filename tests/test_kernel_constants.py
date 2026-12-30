"""usr/src/sys/z8001/memmap.h, the one place of the fixed addresses of the kernel, agrees with the approved map
design/memory.json (plan M3.2); checksys and ld use the same limits."""
import json
import os
import re

import env

SYS = os.path.join(env.ROOT, "usr", "src", "sys")


def read(*path):
    with open(os.path.join(*path), encoding="latin-1") as f:
        return f.read()


def constants():
    """{MM_NAME: value}"""
    found = re.findall(r"^#define\s+(MM_\w+)\s+(\d+)\s", read(SYS, "z8001", "memmap.h"), re.M)
    return {n: int(v) for n, v in found}


def expected(design):
    """the constants as the map says them"""
    data = {a["name"]: int(a["from"], 16) for a in design["data"]}
    u = {a["name"]: (int(a["from"], 16), int(a["to"], 16)) for a in design["u_page"]}
    page = design["page"]
    base, overlay = (next(t[2] - t[1] for t in design["text"] if t[0] == k) for k in ("base text", "overlay"))
    stack = u["kernel return stack"]
    overlays = design["kernel_segments"][1:]
    return {"MM_PAGE": page, "MM_MAILBOX": data["mailboxes"], "MM_DATA": data["data and bss"],
            "MM_SEG5": data["window 5"], "MM_UWINDOW": data["window u"], "MM_RESERVE": data["stack reserve"],
            "MM_UAREA": data["u page"], "MM_UMAPPER": u["mapper words"][0],
            "MM_UOVTAB": u["overlay table of the user"][0], "MM_KRETSTACK": stack[0], "MM_KSTACK": u["stack"][0],
            "MM_KRETENTRY": 4, "MM_KRETENTRIES": (stack[1] - stack[0]) // 4, "MM_KSEG": design["kernel_segments"][0],
            "MM_USEG": 1, "MM_OVSEG1": overlays[0], "MM_NOVL": len(overlays), "MM_BASETEXT": base * page,
            "MM_OVTEXT": overlay * page}


def design():
    return json.loads(read(env.ROOT, "design", "memory.json"))


def test_the_header_agrees_with_the_map():
    assert constants() == expected(design())


def test_checksys_and_ld_use_the_same_limits():
    c, checksys = constants(), read(SYS, "conf", "checksys.c")
    kernel = checksys.split("#ifdef z8001")[1].split("#else")[0]
    kb = dict(re.findall(r"^#define\s+(\w+MAX)\s+KB\((\d+)\)", kernel, re.M))
    assert int(kb["BASEMAX"]) * 1024 == c["MM_BASETEXT"]
    assert int(kb["OVMAX"]) * 1024 == c["MM_OVTEXT"]
    assert int(kb["DATAMAX"]) * 1024 == c["MM_SEG5"]
    ld = read(env.ROOT, "usr", "src", "bin", "ld", "ld.c")
    assert int(re.search(r"#define\s+KNOVL\s+(\d+)", ld).group(1)) == c["MM_NOVL"]
    assert re.search(r"#define\s+KSEG\(n\)\s+\(\(\(n\)\s*\+\s*(\d+)\)\s*<<\s*8\)", ld).group(1) == str(c["MM_OVSEG1"] - 1)


def test_counter_a_changed_address():
    changed = design()
    next(a for a in changed["u_page"] if a["name"] == "kernel return stack")["from"] = "F480"
    assert constants() != expected(changed)
