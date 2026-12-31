"""Host tests of the memory code (plan M3.4): the real sys/sys/subr_rmap.c rounds coremap to pages; estabur(), sureg()
and choverlay() of sys/sys/kern_mman.c make the mapper words of a model for every program format."""
import os
import random
import re
import subprocess

import pytest

import env

SYS = os.path.join(env.ROOT, "usr", "src", "sys")
DATA = os.path.join(env.ROOT, "tests", "data", "kernel")

PARAM = """\
typedef unsigned short ksize_t;
typedef unsigned short memaddr;
typedef char *caddr_t;
#define size_t ksize_t
#define NULL 0
#define NODEV (-1)
extern int runin;
"""


def read(*path):
    with open(os.path.join(*path), encoding="latin-1") as f:
        return f.read()


def cc(directory, sources, flags=()):
    exe = os.path.join(directory, "t")
    r = subprocess.run(["cc", "-std=gnu89", "-w", "-o", exe] + list(flags) + sources, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


def rmap(tmp_path, edits=()):
    """the program of tests/data/kernel/rmap_host.c around subr_rmap.c (with `edits` for counter-checks)"""
    d = str(tmp_path)
    text = read(SYS, "sys", "subr_rmap.c")
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    for name, body in (("param.h", PARAM), ("systm.h", ""), ("vm.h", ""), ("map.h", read(SYS, "h", "map.h")),
                       ("subr_rmap.c", text),
                       ("glue.c", '#include "param.h"\n#include "map.h"\nstruct map coremap[1], swapmap[1];\n'
                                  "int runin;\nwakeup() {} panic(s) char *s; { printf(\"panic %s\\n\", s); exit(1); }\n"
                                  "xumount() {} xuncore() {}\n"
                                  "clear(a, n) unsigned short a, n; { kclear(a, n); }\n"
                                  "memaddr malloc(); memaddr malloc_(m, n) struct map *m; unsigned short n; "
                                  "{ return malloc(m, n); }\n")):
        with open(os.path.join(d, name), "w", encoding="latin-1") as f:
            f.write(body)
    flags = ["-Dz8001", "-DKERNEL", "-I" + d, "-fno-builtin"]
    for name in ("subr_rmap.c", "glue.c"):
        r = subprocess.run(["cc", "-std=gnu89", "-w", "-c", "-Dmalloc=kmalloc"] + flags + [name], cwd=d,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
    return cc(d, [os.path.join(d, "subr_rmap.o"), os.path.join(d, "glue.o"), os.path.join(DATA, "rmap_host.c")])


def rmap_run(exe, seed):
    return subprocess.run([exe, str(seed)], capture_output=True, text=True, timeout=60).stdout.split()


def test_coremap_gives_whole_pages_and_loses_none(tmp_path):
    exe = rmap(tmp_path)
    for seed in range(1, 21):
        out = rmap_run(exe, seed)
        assert out[0] == "ok", (seed, out)
        assert all(int(n) > 30 for n in out[1:]), ("an operation never happened", seed, out)


@pytest.mark.parametrize("edit, message", [
    (("size = PAGES(addr + size) - PAGES(addr);", "size = PAGES(size);"), "given"),
    (("clear(addr + asked, size - asked);", ";"), "tail"),
    (("\t\tsize = PAGES(size);\n", "\t\t;\n"), None),
])
def test_counter_coremap(tmp_path, edit, message):
    out = rmap_run(rmap(tmp_path, [edit]), 1)
    assert out[0] in ("FAIL", "panic"), out
    if message:
        assert message in out, out


def mman(tmp_path, edits=()):
    d = str(tmp_path)
    text = read(SYS, "sys", "kern_mman.c")
    start = text.index("#define	NPAGE	16")
    end = text.index("\n#else\n", start)
    part = text[start:end]
    for old, new in edits:
        assert part.count(old) == 1, old
        part = part.replace(old, new)
    seg = read(SYS, "z8001", "seg.h")
    with open(os.path.join(d, "pgword.h"), "w") as f:
        f.write(re.search(r"^#define\s+PGWORD.*$", seg, re.M).group(0) + "\n")
    main = """
main()
{
	unsigned v[64];
	int n, i;
	for (;;) {
		for (n = 0; n < 9 + NOVL + 1; n++)
			if (scanf("%u", &v[n]) != 1)
				return 0;
		/* nt nd ns sep ovbase dbase nseg curov daddr/textp, then ov_offst[0..15] */
		u.u_procp = &proc; proc.p_textp = v[8] ? &text : 0; text.x_caddr = v[8];
		proc.p_daddr = 4096; proc.p_saddr = 8192; u.u_sep = v[3];
		u.u_ovdata.uo_ovbase = v[4]; u.u_ovdata.uo_dbase = v[5]; u.u_ovdata.uo_nseg = v[6];
		u.u_ovdata.uo_curov = v[7];
		for (i = 0; i <= NOVL; i++) u.u_ovdata.uo_ov_offst[i] = v[9 + i];
		for (i = 0; i < 32; i++) words[i] = 0;
		u.u_error = 0;
		if (estabur((u_int)v[0], (u_int)v[1], (u_int)v[2], (int)v[3], RO)) { printf("nomem\\n"); continue; }
		for (i = 0; i < 32; i++) printf("%u ", words[i]);
		printf("%u %u\\n", table[30], table[31]);
	}
}
"""
    source = os.path.join(d, "mman.c")
    with open(source, "w") as f:
        f.write(read(DATA, "mmu_host.c") + part + main)
    return cc(d, [source], ["-I" + d])


def word(click, prot):
    page = click >> 6
    return (page & 0xff) << 8 | ((page >> 8) & 3) << 3 | prot


def pages(clicks):
    return (clicks + 63) // 64


def model(case):
    """the 32 words (16 I, 16 D) and the two cells of the table that `case` needs, or None for ENOMEM"""
    nt, nd, ns, sep, ovbase, dbase, nseg, curov, textp, off = case
    taddr, daddr, saddr = textp or 4096, 4096, 8192
    ts = dbase if ovbase and nt else nt
    if (pages(ts) > 16 or pages(nd) + pages(ns) >= 16) if sep else (pages(ts) + pages(nd) + pages(ns) >= 16):
        return None
    i, d = [0] * 16, [0] * 16
    for k in range(pages(nt)):
        i[k] = word(taddr + 64 * k, 1)
    data = d if sep else i
    first = 0 if sep else (ovbase + nseg if ovbase and nt else pages(ts))
    for k in range(pages(nd)):
        data[first + k] = word(daddr + 64 * k, 3)
    for k in range(pages(ns)):
        data[16 - pages(ns) + k] = word(saddr + 64 * k, 3 if k else 7)
    if not sep:
        d = list(i)
    cells = (0, None)
    if ovbase and nt:
        if curov:
            for k in range(pages(off[curov] - off[curov - 1])):
                i[ovbase + k] = word(taddr + off[curov - 1] + 64 * k, 1)
                if not sep:
                    d[ovbase + k] = i[ovbase + k]
        cells = (nseg, ovbase | (0 if sep else 0x100))
    return i + d, cells


def cases(seed, count=1500):
    r = random.Random(seed)
    for _ in range(count):
        sep, ov, textp = r.randrange(2), r.randrange(3) == 0, r.choice([0, 1280, 30720, 65000 // 64 * 64])
        nt = r.randrange(1, 900)
        nd, ns = r.randrange(0, 1200), 64 * r.randrange(1, 5)
        off = [nt] + [0] * 15
        ovbase = dbase = nseg = curov = 0
        if ov:
            nt = 64 * r.randrange(1, 8)
            sizes = [64 * r.randrange(1, 4) if k < 4 else 0 for k in range(15)]
            off = [nt]
            for s in sizes:
                off.append(off[-1] + s)
            ovbase, nseg = pages(nt), pages(max(sizes))
            dbase = 64 * (ovbase + nseg)
            curov = r.randrange(0, 5)
        yield (nt, nd, ns, sep, ovbase, dbase, nseg, curov, textp, off)


def mman_run(exe, seed):
    """-> [(case, expected, got)] of the cases that differ"""
    all_cases = list(cases(seed))
    text = "".join(" ".join(map(str, list(c[:9]) + c[9])) + "\n" for c in all_cases)
    out = subprocess.run([exe], input=text, capture_output=True, text=True, timeout=60).stdout.split("\n")
    wrong, seen = [], set()
    for c, line in zip(all_cases, out):
        want = model(c)
        if want is None:
            ok = line == "nomem"
        else:
            got = [int(x) for x in line.split()] if line != "nomem" else []
            words, (nseg, root) = want
            ok = got[:32] == words and got[32] == nseg and (root is None or got[33] == root)
        seen.add((c[3], bool(c[4]), want is None))
        if not ok:
            wrong.append((c, want, line))
    assert len(seen) == 8, ("not every format occurred", seen)
    return wrong


def test_the_mapper_words_of_every_program_format(tmp_path):
    exe = mman(tmp_path)
    for seed in range(1, 6):
        assert mman_run(exe, seed)[:1] == []


@pytest.mark.parametrize("edit", [
    ("if (ctos(ts) + ctos(nd) + ctos(ns) >= NPAGE)", "if (ctos(ts) + ctos(nd) + ctos(ns) > NPAGE)"),
    ("dp[i] = n ? RW | ED : RW | ED | WZ;", "dp[i] = RW | ED;"),
    ("		for (i = 0; i < NPAGE; i++) {\n			ap[NPAGE + i] = ap[i];",
     "		for (i = 0; i < 0; i++) {\n			ap[NPAGE + i] = ap[i];"),
    ("		if (!u.u_sep)\n			setuser(root + i + NPAGE, w);", "		;"),
])
def test_counter_mapper_words(tmp_path, edit):
    assert mman_run(mman(tmp_path, [edit]), 1)
