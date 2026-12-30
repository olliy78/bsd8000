"""cc of 2.11BSD on the Z8001 (plan M1.0): it runs under m8krun and calls cpp, c0, c1, c2, as and ld by their names.
The assembler and loader are those of BSD 8000 (test_ld_system runs it with the seed pair); crt0 and libc are those of the MUTOS seed, converted,
and libc.a gets the run-time routines of our c1."""
import os
import shutil

import pytest

import cpputil
import objconv
import tc

pytestmark = pytest.mark.system
HELLO = '#include <stdio.h>\n#define A_RATHER_LONG_FORMAT "v %d\\n"\nmain(){ long a = 100000L; printf(A_RATHER_LONG_FORMAT, g((int)(a / 7))); return 0; }\n'
OTHER = "int g(x){ return x + 1; }\n"


def members(data):
    at = 2
    while at + 26 <= len(data):
        size = int.from_bytes(data[at + 22:at + 26], "big")
        yield data[at:at + 14].rstrip(b"\0").decode("ascii"), data[at + 26:at + 26 + size]
        at += 26 + size + (size & 1)


class System:
    """a directory with /bin, /lib and a working directory, and cc run in it"""

    def __init__(self, root, tools, program):
        self.root, self.program, self.include = root, program, tools.include
        for name, source in (("bin/as", tools.as_), ("bin/ld", tools.newld if tools.newas else tools.ld), ("lib/cpp", tools.cpp), ("lib/c0", tools.c0),
                             ("lib/c1", tools.c1), ("lib/c2", tools.c2), ("lib/crt0.o", tools.crt0)):
            os.makedirs(root / os.path.dirname(name), exist_ok=True)
            shutil.copy(source, root / name)
            os.chmod(root / name, 0o755)
        helpers, libc = list(members(tc._read(tools.helpers))), list(members(tc._read(tools.libc)))
        library = tc.archive(helpers + libc)
        if tools.newas:             # the new ld takes the new format only
            names = objconv.read_table(tc.LONGNAMES)
            library = objconv.convert_archive(library, names)
            (root / "lib" / "crt0.o").write_bytes(objconv.convert(tc._read(tools.crt0), names))
        (root / "lib" / "libc.a").write_bytes(library)
        os.makedirs(root / "w")
        os.makedirs(root / "new")

    def run(self, *args, program=None):
        return tc.run_guest(program or self.program, list(args), str(self.root / "w"), self.include,
                            mounts={"/bin": str(self.root / "bin"), "/lib": str(self.root / "lib"),
                                    "/new": str(self.root / "new")})

    def write(self, name, text):
        (self.root / "w" / name).write_text(text)

    def files(self):
        return sorted(os.listdir(self.root / "w"))


@pytest.fixture(scope="module")
def cc(c1tools, tmp_path_factory):
    return tc.build_cc(c1tools, str(tmp_path_factory.mktemp("cc-build")))


@pytest.fixture
def system(c1tools, cc, tmp_path):
    s = System(tmp_path, c1tools, cc)
    s.write("h.c", HELLO)
    s.write("g.c", OTHER)
    return s


def calls(output):
    """the lines that -d writes -> [(program, [arguments])]"""
    return [(line.split(":")[0], line.split()[2:]) for line in output.splitlines() if line.startswith("/") and ": " in line]


def test_compile_link_run(system):
    status, output = system.run("-d", "-o", "p", "h.c", "g.c")
    assert status == 0, output
    assert [p for p, _ in calls(output)] == ["/lib/cpp", "/lib/c0", "/lib/c1", "/bin/as"] * 2 + ["/bin/ld"]
    assert "-V" not in sum((a for _, a in calls(output)), [])
    assert system.run(program=str(system.root / "w" / "p")) == (0, "v 14286\n")
    assert system.files() == ["g.c", "g.o", "h.c", "h.o", "p"]


def test_long_names_through_cc_as_and_ld(system):
    system.write("a.c", "int a_rather_long_name_number_one = 7;\nint a_rather_long_name_number_two = 5;\n")
    system.write("b.c", 'extern int a_rather_long_name_number_one, a_rather_long_name_number_two;\n#include <stdio.h>\n'
                        'main(){ printf("%d %d\\n", a_rather_long_name_number_one, a_rather_long_name_number_two); return 0; }\n')
    status, output = system.run("-o", "p", "a.c", "b.c")
    assert status == 0, output
    assert system.run(program=str(system.root / "w" / "p")) == (0, "7 5\n")


def test_one_file_leaves_no_object(system):
    system.write("m.c", "main(){ return 3; }\n")
    assert system.run("m.c")[0] == 0 and "m.o" not in system.files()
    assert system.run(program=str(system.root / "w" / "a.out"))[0] == 3


def test_optimizer_and_separate_i_and_d(system):
    status, output = system.run("-d", "-O", "-i", "-o", "p", "h.c", "g.c")
    assert status == 0, output
    assert [p for p, _ in calls(output)][:5] == ["/lib/cpp", "/lib/c0", "/lib/c1", "/lib/c2", "/bin/as"]
    assert "-i" in calls(output)[-1][1]
    assert (system.root / "w" / "p").read_bytes()[:2] == b"\xe8\x11"
    assert system.run(program=str(system.root / "w" / "p")) == (0, "v 14286\n")


def test_stop_after_assembler_or_compiler(system):
    assert system.run("-c", "g.c")[0] == 0 and system.files() == ["g.c", "g.o", "h.c"]
    assert system.run("-S", "g.c")[0] == 0 and "g.s" in system.files()
    assert system.run("-c", "g.s", "-o", "x.o")[0] == 0 and "x.o" in system.files()
    status, output = system.run("-o", "g.c", "h.c")
    assert status != 0 and "would overwrite" in output and (system.root / "w" / "g.c").read_text() == OTHER


def test_preprocessor_options(system):
    system.write("p.c", "#include <i.h>\nA B /* c */ unix z8001\n")
    os.makedirs(system.root / "w" / "d")
    system.write("d/i.h", "from_d\n")
    status, output = system.run("-E", "-Id", "-DA=1", "-DB", "-UB", "p.c")
    assert status == 0 and cpputil.tokens(output.encode()) == [b"from_d", b"1", b"B", b"1", b"1"] and "#" in output, output
    status, output = system.run("-E", "-C", "-Id", "p.c")
    assert "/* c */" in output
    status, output = system.run("-P", "-Id", "p.c")
    assert status == 0 and "#" not in (system.root / "w" / "p.i").read_text(), output
    status, output = system.run("-M", "-Id", "p.c")
    assert status == 0 and "p.o: d/i.h" in output.splitlines(), output


def test_names_of_passes(system):
    """-t takes the passes it names from the directory of -B; -p asks for the profiling start and library"""
    shutil.copy(system.root / "lib" / "cpp", system.root / "new" / "cpp")
    os.chmod(system.root / "new" / "cpp", 0o755)
    status, output = system.run("-d", "-c", "-B/new/", "-tp", "g.c")
    assert status == 0 and [p for p, _ in calls(output)] == ["/new/cpp", "/lib/c0", "/lib/c1", "/bin/as"], output
    status, output = system.run("-d", "-p", "-w", "g.c")
    got = dict(calls(output))
    assert "-P" in got["/lib/c0"] and "-w" in got["/lib/c0"]
    assert "/lib/mcrt0.o" in got["/bin/ld"] and got["/bin/ld"][-1] == "-lc_p"


def test_errors_give_a_status(system):
    system.write("bad.c", "main(){ x }\n")
    status, output = system.run("bad.c")
    assert status != 0 and "bad.c:1:" in output and "a.out" not in system.files()
    system.write("bad.s", "this is not assembler !!!\n")
    status, output = system.run("-c", "bad.s")
    assert status != 0 and "syntax error" in output
    status, output = system.run("-c", "no.c")
    assert status != 0 and "no.c" in output
    system.write("e.c", "#if 1\n")
    status, output = system.run("-c", "e.c")
    assert status != 0 and "unterminated conditional" in output
    system.write("u.c", "main(){ nothing(); }\n")
    assert system.run("u.c")[0] != 0


def test_a_missing_pass(system):
    os.unlink(system.root / "lib" / "c1")
    status, output = system.run("-c", "g.c")
    assert status != 0 and "Can't find /lib/c1" in output
