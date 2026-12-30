"""setjmp, longjmp and signals of the libc of 2.11BSD (plan M1.6): tests/data/libc/jmp.c under m8krun --abi bsd."""
import pytest

import libcutil

pytestmark = pytest.mark.system

CHECKS = {"plain": ["value", "zero", "_value"], "registers": ["registers", "local", "repeat"],
          "fromhandler": ["fromhandler", "_fromhandler", "mask"], "altstack": ["altstack"], "storm": ["storm"],
          "restart": ["interrupted", "restarted", "siginterrupt"], "suspend": ["sigpause"]}


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    return libcutil.Libc(tmp_path_factory.mktemp("libc"))


@pytest.fixture(scope="module")
def program(lib):
    return lib.program("jmp", {"jmp.c": libcutil.text("jmp.c")})


def check(program, tmp_path, name):
    status, out = libcutil.run(program, tmp_path, [name], timeout=120)
    want = "".join("ok %s\n" % c for c in CHECKS[name]) + "end\n"
    assert status == 0 and out == want, (status, out[-1500:])


@pytest.mark.parametrize("name", list(CHECKS))
def test_checks(program, tmp_path, name):
    check(program, tmp_path, name)


# ---- counter-checks: each library has one fault and the check named sees it

OLD_CSV = ("z8001/crt/csv.s", [("\tld\tr5,r15\n\tinc\tr5,#12\n\tld\tr14,r5\n", "\tld\tr14,r15\n\tinc\tr14,#12\n")])


@pytest.mark.parametrize("edits, name", [
    ([("z8001/gen/rollback.s", [("\tldm\tr8,%FFF4(r4),#6\n", "")])], "registers"),
    ([OLD_CSV], "storm"),
    ([("z8001/gen/setjmp.s", [("\tinc\tr1,#2\n\tpush\t@r15,r1\n", "\tinc\tr1,#2\n\tpush\t@r15,#0\n")])], "fromhandler"),
], ids=["no-rollback", "old-csv", "mask-not-read"])
def test_counter(tmp_path, edits, name):
    bad = libcutil.Libc(tmp_path / "libc", edits=dict(edits))
    path = bad.program("jmp", {"jmp.c": libcutil.text("jmp.c")})
    with pytest.raises(AssertionError):
        check(path, tmp_path, name)
