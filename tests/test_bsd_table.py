"""The table of the calls of `m8krun --abi bsd` against usr/src/sys/sys/init_sysent.c (plan M1.5)."""
import subprocess

import bsdutil

# what a call returns that m8krun does not perform (doc/syscall.md, section 6)
REFUSED = {"smount": "EPERM", "umount": "EPERM", "ptrace": "EINVAL", "phys": "EPERM", "reboot": "EPERM", "nonet": "EPROTONOSUPPORT",
           "settimeofday": "EPERM", "adjtime": "EPERM", "setquota": "EINVAL", "qquota": "EINVAL", "nostk": "EINVAL",
           "ucall": "EPERM", "nosys": "SIGSYS", "fetchi": "SIGSYS", "fperr": "SIGSYS"}


def test_table_matches_sysent(seed):
    r = subprocess.run([bsdutil.m8krun(), "--bsd-calls"], capture_output=True, text=True, check=True)
    table = [line.split() for line in r.stdout.splitlines()]
    assert [(int(n), name, int(narg)) for n, name, narg, what in table] == bsdutil.sysent()
    assert {(name, what) for _, name, _, what in table if what != "implemented"} == set(REFUSED.items())
    assert len(table) == 156
