"""sh of 2.11BSD PL500 (plan M4.5): the Bourne shell before System V, without functions.  Variables, quoting, here
documents, pipes, redirection, control flow, trap, exit status, background processes, set, and large data."""
import pytest

import cmdutil

pytestmark = pytest.mark.system

NAMES = ["cat", "echo", "expr", "grep", "kill", "ls", "pwd", "rm", "sed", "sh", "sleep", "sort", "test", "tr", "wc"]


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    return cmdutil.System(tmp_path_factory.mktemp("sys"), NAMES)


# id -> script, standard output, exit status
CASES = {
    "variables": ("a=1; b=$a$a; echo $b ${b}2 ${c-unset} ${c-x}.\n", "11 112 unset x.\n", 0),
    "default-assign": ("echo ${v=set} $v; echo ${v+alt} ${w+alt}.\n", "set set\nalt .\n", 0),
    "environment": ("A=1 sh -c 'echo $A'; B=2; sh -c 'echo b=$B'; export B; sh -c 'echo b=$B'\n", "1\nb=\nb=2\n", 0),
    "readonly": ("r=1; readonly r; echo $r; r=2; echo not reached\n", "1\n", 1),
    "positional": ("set a b 'c d'; echo $# $1 $3; shift; echo $# $*\nfor x in \"$@\"; do echo \"[$x]\"; done\n",
                   "3 a c d\n2 b c d\n[b]\n[c d]\n", 0),
    "special": ("true_=x; false; echo $?; test 1; echo $?; echo $0\n", "1\n0\n/w/.script\n", 0),
    "quoting": ("x='a  b'; echo $x; echo \"$x\"; echo '$x' \"\\$x\" \\$x \"'\" '\"'\n",
                "a b\na  b\n$x $x $x ' \"\n", 0),
    "backslash": ("echo a\\ \\ b \\* \\\\ one\\\ntwo\n", "a  b * \\ onetwo\n", 0),
    "substitution": ("x=`echo a b`; echo \"$x\" `expr 6 \\* 7`; n=`echo 'l1\nl2' | wc -l`; echo $n\n", "a b 42\n2\n", 0),
    "glob": ("for f in b a .h c1 c2; do >$f; done; echo *; echo c?; echo [ab]; echo .h*; echo z*; echo 'c*'\n",
             "a b c1 c2\nc1 c2\na b\n.h\nz*\nc*\n", 0),
    "here": ("v=val\ncat <<!\nx $v `echo sub` \\$v\n!\ncat <<'!'\nx $v `echo sub`\n!\n", "x val sub $v\nx $v `echo sub`\n", 0),
    "here-loop": ("for i in 1 2; do cat <<END\nline $i\nEND\ndone\n", "line 1\nline 2\n", 0),
    "pipes": ("echo 'c\nb\na' | sort | tr a-z A-Z | sed 's/^/> /'; echo one two | wc -w\n", "> A\n> B\n> C\n       2\n", 0),
    # the status of a pipeline is that of the first failing command that is waited for (service.c, await)
    "pipe-status": ("echo x | grep y; echo $?; grep y </dev/null | cat; echo $?; sh -c 'exit 0' | sh -c 'exit 3'; echo $?\n",
                    "1\n1\n3\n", 0),
    "redirect": ("echo a >f; echo b >>f; cat <f; cat f >g 2>&1; wc -l <g; ls nothing 2>e >o; cat e; wc -c <o\n",
                 "a\nb\n       2\nnothing not found\n       0\n", 0),
    "dup": ("echo err >&2; (echo both; echo two >&2) 2>&1 | wc -l\n", "       2\n", 0),
    "close": ("echo a >&- ; echo $?\n", "0\n", 0),
    "exec-redirect": ("exec >f; echo in f; exec >&2; cat f\n", "", 0),
    "if": ("for i in 1 2 3; do if test $i = 1; then echo one; elif [ $i = 2 ]; then echo two; else echo more; fi; done\n",
           "one\ntwo\nmore\n", 0),
    "and-or": ("true_() { :; }\n", None, None),
    "and-or-list": ("test 1 = 1 && echo yes || echo no; test 1 = 2 && echo yes || echo no\n", "yes\nno\n", 0),
    "while": ("n=0; while test $n -lt 4; do n=`expr $n + 1`; done; echo $n\n", "4\n", 0),
    "until": ("n=3; until [ $n = 0 ]; do echo $n; n=`expr $n - 1`; done\n", "3\n2\n1\n", 1),       # the last test
    "break-continue": ("for i in 1 2 3 4 5; do test $i = 2 && continue; test $i = 4 && break; echo $i; done\n"
                       "for a in 1 2; do for b in 1 2; do break 2; done; echo no; done; echo out\n", "1\n3\nout\n", 0),
    "case": ("for w in apple 7 .x yes -q; do case $w in [0-9]*) echo num;; .?) echo dot;; y|yes) echo yes;; -*) echo opt;;"
             " *) echo word;; esac; done\n", "word\nnum\ndot\nyes\nopt\n", 0),
    "for-args": ("set x y; for a do echo $a; done\n", "x\ny\n", 0),
    "subshell": ("a=1; (a=2; cd /; echo $a `pwd`); echo $a `pwd`\n", "2 /\n1 /w\n", 0),
    "braces": ("{ echo a; echo b; } | wc -l; { x=1; }; echo $x\n", "       2\n1\n", 0),
    "eval": ("x=y; y=z; eval echo \\$$x; c='echo a; echo b'; eval $c\n", "z\na\nb\n", 0),
    "dot": ("echo 'v=sourced' >s; . ./s; echo $v\n", "sourced\n", 0),
    "read": ("echo 'one two three' >f; exec <f; read a b; echo \"[$a][$b]\"\n", "[one][two three]\n", 0),
    "read-redirected": ("read a </dev/null\n", "", 1),        # no redirection of a built-in command
    "ifs": ("IFS=:; x=a:b:c; for w in $x; do echo $w; done\n", "a\nb\nc\n", 0),
    "exit": ("echo a; exit 7; echo b\n", "a\n", 7),
    "exit-status": ("false\n", "", 1),
    "not-found": ("nothing_at_all; echo $?\n", "1\n", 0),
    "set-e": ("set -e; test 1 = 1; echo a; false; echo b\n", "a\n", 1),
    # -e ends the shell for every command that fails, also in a condition
    "set-e-condition": ("set -e; echo a; false || echo or; echo end\n", "a\n", 1),
    "set-u": ("set -u; echo $undefined_one; echo no\n", "", 1),
    "set-n": ("set -n; echo no\n", "", 0),
    "set-f-x": ("set -x; echo hi\n", "hi\n", 0),
    "colon": (": ignored; echo $?\n", "0\n", 0),
    "background": ("(sleep 1; echo bg) >f & echo fg; wait; cat f\n", "fg\nbg\n", 0),
    "background-pid": ("sleep 5 & p=$!; kill $p; wait $p; echo $p | grep -c '^[0-9]*$'\n", "1\n", 0),
    "trap-exit": ("trap 'echo bye' 0; echo hi\n", "hi\nbye\n", 0),
    "trap-signal": ("trap 'echo caught' 2; (kill -2 $$; sleep 1); echo after\n", "caught\nafter\n", 0),
    "trap-ignore": ("trap '' 15; kill $$; echo still here\n", "still here\n", 0),
    "trap-reset": ("trap 'echo x' 15; trap 15; kill $$; echo no\n", "", None),
    "test-builtin": ("x=; [ -n \"$x\" ] || echo empty; [ 3 -gt 2 -a -d . ] && echo both\n", "empty\nboth\n", 0),
    "long-if": ("if test -f nothing\nthen\n  echo a\nelse\n  if :\n  then echo b\n  fi\nfi\n", "b\n", 0),
    "comment": ("echo a # echo b\n# echo c\necho d#e\n", "a\nd#e\n", 0),
    "syntax-error": ("echo a\nfi\necho b\n", "a\n", 2),
    "syntax-unclosed": ("if true; then echo x\n", "", 2),
}
del CASES["and-or"]                                                 # no functions: test_no_functions


@pytest.mark.parametrize("name", CASES)
def test_sh(system, tmp_path, name):
    script, out, status = CASES[name]
    got = system.sh(tmp_path, script, timeout=30)
    assert got.out == out, got
    if status is None:
        assert got.status != 0, got
    else:
        assert got.status == status, got


@pytest.mark.parametrize("script, message", [
    ("echo ${a?gone}; echo no\n", "a: gone"),
    ("cat <nothing\n", "nothing: cannot open"),
    ("echo >/no/such/dir/x\n", "cannot create"),
    ("shift 5\n", "cannot shift"),
    ("r=1; readonly r; r=2\n", "is read only"),
    ("nothing_at_all\n", "not found"),
])
def test_messages(system, tmp_path, script, message):
    got = system.sh(tmp_path, script)
    assert message in got.err + got.out, got


def test_no_functions(system, tmp_path):
    """the shell of PL500 has no functions (they came with System V)"""
    got = system.sh(tmp_path, "f() { echo in f; }\nf\n")
    assert got.status == 2 and "syntax error" in got.err, got


def test_exit_of_an_interactive_shell(system, tmp_path):
    got = system.run(tmp_path, ["sh"], stdin="for w in x y; do echo $w; done\n")
    assert (got.status, got.out, got.err) == (0, "x\ny\n", ""), got
    got = system.run(tmp_path, ["sh", "-c", "echo $1 $2; exit 4", "name", "a", "b"])
    assert (got.status, got.out) == (4, "a b\n"), got
    got = system.run(tmp_path, ["sh", "-c", "exit 0"])
    assert got.status == 0, got


# ---- large data: PL500's sh gets its memory by catching SIGSEGV and lets the instruction run again, which the Z8001
# cannot do (stak.c, needbrk)

NAMES_200 = ["name_of_a_file.%03d" % i for i in range(200)]     # 3,800 bytes of arguments


def test_long_variables(system, tmp_path):
    got = system.sh(tmp_path, "y=a; for i in 1 2 3 4 5 6 7 8 9 10 11 12; do y=$y$y; done\n"
                              "echo \"$y\" | wc -c; z=\"$y\"x; echo \"$z\" | wc -c\ncat <<! | wc -c\n$z\n!\n")
    assert got.out.split() == ["4097", "4098", "4098"], got
    # exported to a child, which passes it on to echo: 2,048 bytes twice fit into the 5,120 of exec
    got = system.sh(tmp_path, "y=a; for i in 1 2 3 4 5 6 7 8 9 10 11; do y=$y$y; done; export y\n"
                              "sh -c 'echo \"$y\" | wc -c'\n")
    assert got.out.split() == ["2049"], got


@pytest.mark.parametrize("size", [6100, 6200, 9000, 14000])
def test_one_item_longer_than_the_reserve(system, tmp_path, size):
    """a single string beyond BRKRSRV, in every place that builds one"""
    text = ("0123456789" * (size // 10 + 1))[:size]
    cmdutil.files(tmp_path, {"f": text + "\n"})
    for script in ("x=`cat f`\n", "read x\n", "x=%s\n" % text, "x='%s'\n" % text,
                   'x="%s"\n' % text, "for x in `cat f`; do :; done\n"):
        got = system.sh(tmp_path, script + "cat >out <<!\n$x\n!\necho $?\n", stdin=text + "\n")
        assert (got.status, got.out, got.err) == (0, "0\n", ""), (script[:20], got.err[:200])
        assert cmdutil.read(tmp_path, "out") == text + "\n", script[:20]


def test_no_space_is_reported(system, tmp_path):
    cmdutil.files(tmp_path, {"f": "x" * 60000 + "\n"})
    got = system.sh(tmp_path, "x=`cat f`\necho not reached\n")
    assert got.status != 0 and "no space" in got.err and got.out == "", got


def test_many_arguments(system, tmp_path):
    cmdutil.files(tmp_path, {"d/" + n: "" for n in NAMES_200})
    got = system.sh(tmp_path, "cd d; echo * | wc -w; x=`ls`; set $x; echo $# $200; for f in *; do echo $f; done | wc -l\n"
                              "A=$HOME; ls * | wc -l; echo *\nrm *; echo $?; ls | wc -l\n")
    lines = got.out.splitlines()
    assert [x.split()[0] for x in lines[:4]] == ["200"] * 4, got
    assert lines[4].split() == NAMES_200, got
    assert lines[5:] == ["0", "       0"], got


def test_too_many_arguments(system, tmp_path):
    cmdutil.files(tmp_path, {"d/x%04d_of_many_files" % i: "" for i in range(300)})
    got = system.sh(tmp_path, "cd d; rm *; echo $?; ls | wc -l\n")
    assert "arg list too long" in got.err and got.out.split() == ["1", "300"], got


def test_many_commands(system, tmp_path):
    """a long script and a deep loop: the shell's own memory grows and shrinks"""
    script = "".join("v%d=%s; " % (i, "x" * 40) for i in range(120)) + "echo $v119 | wc -c\n"
    script += "n=0; while test $n -lt 60; do n=`expr $n + 1`; s=$s.$n; done; echo $s | wc -c\n"
    got = system.sh(tmp_path, script, timeout=60)
    assert got.out.split() == ["41", str(sum(len(str(i)) + 1 for i in range(1, 61)) + 1)], got
