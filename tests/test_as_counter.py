"""Counter-checks of the tests of the new as and of the long names (plan M1.1b): a build with one deliberate mistake,
and the test of the property must fail."""
import pytest

import tc
import test_as
import test_as_limits
import test_as_table
from asutil import assemble, function, module, ok

pytestmark = pytest.mark.system


def runner(program, directory):
    count = [0]

    def go(text, *args, **kw):
        count[0] += 1
        kw.setdefault("timeout", 120)
        return assemble(program, directory / str(count[0]), text, *args, **kw)

    return go


# name: (module, old, new, the test that must fail, how it is called)
#   "run": test(run); "broken": test(program, directory); "tools": test(toolset with the program, directory)
AS = {
    "names of 31": ("as.h", "#define\tNAMELEN\t\t32", "#define\tNAMELEN\t\t31",
                    lambda t: test_as.test_names_that_differ_only_at_their_last_character(t.run, 32)),
    "names of 8": ("as.h", "#define\tNAMELEN\t\t32", "#define\tNAMELEN\t\t8",
                   lambda t: test_as.test_names_that_differ_only_at_their_last_character(t.run, 9)),
    "names of 33": ("as.h", "#define\tNAMELEN\t\t32", "#define\tNAMELEN\t\t33",
                    lambda t: test_as.test_names_are_cut_to_32_characters(t.run)),
    "status of pass 1": ("as_main.c", "creat(oname, 0666);\n\t\tquit(2);", "creat(oname, 0666);\n\t\tquit(0);",
                         lambda t: test_as.test_no_module(t.run, "junk\n")),
    "length of the string table": ("as_main.c", "size = strxlen + 4;", "size = strxlen;",
                                   lambda t: test_as.test_one_symbol(t.run)),
    "name of the module": ("as_main.c", "streams[ST_SYM].st_n = 0;\n\t\tstrxlen = 0;\n\t\touthead = outtail = 0;", ";",
                           lambda t: test_as.test_no_symbol_but_the_module(t.run)),
    "newline between files": ("as_main.c", "if (lastc != '\\n') {", "if (lastc == 0) {",
                              lambda t: test_as.test_several_files_are_one_text(t.run)),
    "segment of the text": ("as_misc.c", "return (t << 1);", "return ((t << 1) + 2);",
                            lambda t: test_as.test_text_relocation(t.run)),
    "mode with externals": ("as_misc.c", "outmod = 0666;", ";",
                            lambda t: test_as.test_mode_of_the_output(t.run)),
    "size of a common": ("as_dir.c", "if (sp->s_t == 32)", "if (sp->s_t == 31)",
                         lambda t: test_as.test_common_bss_and_globals(t.tools, t.seed, t.program, t.directory)),
    "ldm of the MUTOS as": ("as_code.c", "g90e2 = g90b0[0];\nwords:", "g90e2 = g90b0[1];\nwords:",
                            lambda t: test_as_table.test_ldm_to_memory(t.program, t.directory, "_x", 0x5c09)),
    "an opcode": ("as_tabd.h", "0x3900", "0x3A00",
                  lambda t: test_as_table.compare_table(t.seed.as_, t.program, t.directory, [("LDPS", "@r2")])),
    "undefined symbols": ("as_hash.c", "if (uflag)", "if (1)",
                          lambda t: test_as.test_undefined_symbol_without_u(t.run)),
    "space for symbols": ("as_hash.c", "if (symend - symcur < size)", "if (0)",
                          lambda t: test_as_limits.test_symbol_space(t.run)),
    "number of procedures": ("as.h", "#define\tNAREA\t\t400", "#define\tNAREA\t\t401",
                             lambda t: test_as_limits.test_procedures_of_a_module(t.run)),
    "constant text": ("as_dir.c", "if (gca06 >= cpool0 + CPSIZE)\n\t\t\t\t\tdie", "if (0)\n\t\t\t\t\tdie",
                      lambda t: test_as_limits.test_constant_text(t.run)),
}


class Broken:
    def __init__(self, program, tools, seed, directory):
        self.program, self.seed, self.directory = program, seed, directory
        self.tools = tools.replace(as_=program)
        self.run = runner(program, directory)


@pytest.mark.parametrize("name", sorted(AS))
def test_a_broken_as_is_seen(c1tools, seedtools, tmp_path, name):
    source, old, new, test = AS[name]
    program = tc.build_as(c1tools, str(tmp_path / "build"), edits={source: [(old, new)]})
    with pytest.raises(AssertionError):
        test(Broken(program, c1tools, seedtools, tmp_path / "run"))


def test_a_broken_check_of_the_symbol_number_is_seen(c1tools, tmp_path):
    """with room for 8 symbol numbers the ninth must be refused (test_symbols_for_relocation)"""
    program = tc.build_as(c1tools, str(tmp_path / "build"),
                          edits={"as.h": [("#define\tMAXREL\t\t4096", "#define\tMAXREL\t\t8")],
                                 "as_misc.c": [("sp->s_w >= MAXREL", "sp->s_w > MAXREL")]})
    r = assemble(program, tmp_path / "1", test_as_limits.calls(["_s%d" % k for k in range(9)]))
    assert r.status == 0            # the correct build ends with status 2


def test_c1_cutting_names_is_seen(c1tools, tmp_path):
    c1 = tc.build_c1(c1tools, str(tmp_path / "c1"), edits={"z8001/c11.c": [('printf("%s", s);', 'printf("%.8s", s);')]})
    with pytest.raises((AssertionError, tc.ToolError)):
        test_as.test_long_names_run(c1tools.replace(c1=c1), tmp_path / "run", False)


def test_c2_with_short_operands_is_seen(c1tools, tmp_path):
    c2 = tc.build_c2(c1tools, str(tmp_path / "c2"),
                     edits={"c2.h": [("#define\tMAXOP\t(MAXCPS + 16)", "#define\tMAXOP\t(MAXCPS + 1)")]})
    with pytest.raises(AssertionError):
        test_as.test_c2_does_the_same_with_long_names(c1tools.replace(c2=c2), tmp_path / "run")


def test_the_signed_quotient_of_c1_is_seen(seed, c1tools, tmp_path):
    """built by the seed compiler, as stage 1 is: its unsigned division is what went wrong"""
    c1 = tc.build_c1(seed, str(tmp_path / "c1"),
                     edits={"c11.c": [("breq((int)(((long)swp->swval & 0177777L)/tabs),",
                                       "breq((int)((unsigned)swp->swval/tabs),")]})
    with pytest.raises(AssertionError):
        test_as.test_switch_with_values_of_the_upper_half(c1tools.replace(c1=c1), tmp_path / "run")
