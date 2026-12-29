"""M0.6, M0.7: the shared kernel code of PL500 compiles for the Z8001, its size and the estimate of its data space"""
import pytest

import kprobe
import tc


@pytest.fixture(scope="module")
def modules():
    return kprobe.run()


def test_every_module_compiles_and_assembles(modules):
    good, bad = modules
    assert not bad, {n: str(e)[:300] for n, e in bad.items()}
    assert len(good) == len(kprobe.sources()) >= 68


def test_sizes_have_a_ceiling(modules):
    """measured 2026-12-29 without optimizer: text 104,474, data 3,778; more is a step back of the compiler"""
    good, _ = modules
    assert sum(r["text"] for r in good.values()) <= 105000
    assert sum(r["data"] + r["bss"] for r in good.values()) <= 4000


def test_a_broken_module_is_reported():
    good, bad = kprobe.run(["sys/no_such_file.c"])
    assert not good and list(bad) == ["sys/no_such_file.c"]


def test_structures_agree_with_a_count_by_hand():
    s = kprobe.struct_sizes()
    assert s["label_t"] == 10 * 2                   # pc, r8 to r15, __ovno
    assert s["callout"] == 4 * 2                    # c_time, c_arg, c_func, c_next
    assert s["mapent"] == 2 * 2                     # m_size, m_addr
    assert s["cblock"] == 32                        # CBSIZE and the pointer
    assert s["file"] == 2 + 1 + 1 + 2 + 2 + 4       # f_flag, f_type, f_count, f_msgcount, f_data, f_offset


def test_tables_agree_with_the_formulas(modules):
    good, _ = modules
    s = kprobe.struct_sizes()
    for users in (2, 6):
        nproc = 10 + 7 * users
        ninode = nproc + 16 + users + 22
        nfile = 8 * ninode // 10 + 20
        main_tables = (nproc * s["proc"] + ninode * s["inode"] + nfile * s["file"] + (26 + users) * s["text"]
                       + (16 + users) * s["callout"] + 32 * s["buf"] + nproc * s["mapent"] + (9 * nproc) // 10 * s["mapent"])
        tables = dict(kprobe.data_estimate(users, good))["param.c: tables"]
        # the rest: mount table, heads of the buffer lists, pointers
        assert main_tables < tables < main_tables + 6 * s["mount"] + 600, (users, main_tables, tables)


def test_gate_g0_data_space(modules):
    """6 users, no network: at least 4 KB of the 64 KB are left"""
    good, _ = modules
    assert 65536 - sum(b for _, b in kprobe.data_estimate(6, good)) >= 4096


def test_clists_inside_cost_more(modules):
    good, _ = modules
    inside, outside = (sum(b for _, b in kprobe.data_estimate(6, good, clists_outside=o)) for o in (False, True))
    assert inside - outside >= 68 * 32 - 2


def test_changed_kernel_files_name_the_z8001():
    for name in ("h/types.h", "sys/kern_clock.c", "sys/kern_fork.c", "sys/syscalls.c"):
        assert b"z8001" in tc._read(kprobe.SYS + "/" + name)
