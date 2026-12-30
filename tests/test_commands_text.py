"""The text commands of plan M4.5 (doc/commands.md): at least three typical calls and one error case each, as 2.11BSD
(source and manual page) behaves."""
import pytest

import cmdutil

pytestmark = pytest.mark.system

NAMES = ["basename", "cat", "cmp", "diff", "diffh", "echo", "ed", "egrep", "expr", "grep", "head", "od", "sed", "sh", "sort",
         "tail", "tee", "tr", "uniq", "wc"]

T = "the quick brown fox\njumps over\nthe lazy dog\nThe end\n"
N = "10\n9\n-3\n100\n0\n25\n9\n"
F = {"t": T, "n": N, "u": "a\na\nb\nc\nc\nc\n", "o": "b\nc\n", "k": "b 2\na 10\nc 3\na 9\n"}


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    return cmdutil.System(tmp_path_factory.mktemp("sys"), NAMES)


def numbered(text):
    return "".join("%6d\t%s\n" % (k + 1, s) for k, s in enumerate(text.splitlines()))


# id -> argv, status, standard output, part of standard error
CASES = {
    "echo": (["echo", "a", "b  c", "-n"], 0, "a b  c -n\n", ""),
    "echo-n": (["echo", "-n", "x", "y"], 0, "x y", ""),
    "echo-none": (["echo"], 0, "\n", ""),
    "cat": (["cat", "t", "n"], 0, T + N, ""),
    "cat-n": (["cat", "-n", "t"], 0, numbered(T), ""),
    "cat-b-s": (["cat", "-b", "-s", "blank"], 0, "     1\ta\n\n     2\tb\n", ""),
    "cat-missing": (["cat", "t", "nothing"], 1, T, "nothing: No such file or directory"),
    "wc": (["wc", "t"], 0, "       4      11      52 t\n", ""),
    "wc-l": (["wc", "-l", "t", "n"], 0, "       4 t\n       7 n\n      11 total\n", ""),
    "wc-w": (["wc", "-w", "t"], 0, "      11 t\n", ""),
    "wc-missing": (["wc", "nothing"], 0, "", "nothing: No such file or directory"),     # wc.c exits 0
    "grep-n": (["grep", "-n", "the", "t"], 0, "1:the quick brown fox\n3:the lazy dog\n", ""),
    "grep-ci": (["grep", "-c", "-i", "^the", "t"], 0, "3\n", ""),
    "grep-v": (["grep", "-v", "e", "t"], 1, "", ""),
    "grep-none": (["grep", "nothing", "t"], 1, "", ""),
    "grep-bad": (["grep", "a\\)", "t"], 2, "", "grep: RE error"),
    "egrep": (["egrep", "(fox|dog)$", "t"], 0, "the quick brown fox\nthe lazy dog\n", ""),
    "egrep-v": (["egrep", "-v", "q+u|j[a-z]+s", "t"], 0, "the lazy dog\nThe end\n", ""),
    "egrep-c": (["egrep", "-c", "o.?g|e n", "t"], 0, "1\n", ""),
    "egrep-none": (["egrep", "xyz", "t"], 1, "", ""),
    "egrep-bad": (["egrep", "(a", "t"], 2, "", "egrep:"),
    "sed-s": (["sed", "-n", "s/the \\([a-z]*\\) /\\1: /p", "t"], 0, "quick: brown fox\nlazy: dog\n", ""),
    "sed-d": (["sed", "2,3d", "t"], 0, "the quick brown fox\nThe end\n", ""),
    "sed-y": (["sed", "y/abc/ABC/;$!G", "o"], 0, "B\n\nC\n", ""),
    "sed-q": (["sed", "2q", "t"], 0, "the quick brown fox\njumps over\n", ""),
    "sed-bad": (["sed", "k", "t"], 2, "", "Unrecognized command"),
    "sed-missing": (["sed", "p", "nothing"], 0, "", "nothing"),
    "sort": (["sort", "o", "u"], 0, "a\na\nb\nb\nc\nc\nc\nc\n", ""),
    "sort-n": (["sort", "-n", "n"], 0, "-3\n0\n9\n9\n10\n25\n100\n", ""),
    "sort-u-r": (["sort", "-u", "-r", "n"], 0, "9\n25\n100\n10\n0\n-3\n", ""),
    "sort-key": (["sort", "+1n", "k"], 0, "b 2\nc 3\na 9\na 10\n", ""),
    "sort-f": (["sort", "-f", "t"], 0, "jumps over\nThe end\nthe lazy dog\nthe quick brown fox\n", ""),
    "sort-missing": (["sort", "nothing"], 1, "", "nothing"),
    "uniq": (["uniq", "u"], 0, "a\nb\nc\n", ""),
    "uniq-c": (["uniq", "-c", "u"], 0, "   2 a\n   1 b\n   3 c\n", ""),
    "uniq-d": (["uniq", "-d", "u"], 0, "a\nc\n", ""),
    "uniq-u": (["uniq", "-u", "u"], 0, "b\n", ""),
    "uniq-missing": (["uniq", "nothing"], 1, "", "cannot open"),
    "head-2": (["head", "-2", "t"], 0, "the quick brown fox\njumps over\n", ""),
    "head": (["head", "n"], 0, N, ""),
    "head-two": (["head", "-1", "o", "u"], 0, "==> o <==\nb\n\n==> u <==\na\n", ""),
    "head-missing": (["head", "nothing"], 1, "", "nothing"),
    "tail": (["tail", "-2", "t"], 0, "the lazy dog\nThe end\n", ""),
    "tail-plus": (["tail", "+3", "t"], 0, "the lazy dog\nThe end\n", ""),
    "tail-c": (["tail", "-4c", "t"], 0, "end\n", ""),
    "tail-r": (["tail", "-r", "o"], 0, "c\nb\n", ""),
    "tail-missing": (["tail", "nothing"], 1, "", "nothing"),
    "cmp-same": (["cmp", "t", "t"], 0, "", ""),
    "cmp-differ": (["cmp", "o", "u"], 1, "o u differ: char 1, line 1\n", ""),
    "cmp-l": (["cmp", "-l", "o", "p"], 1, "     3 143 144\n", ""),
    "cmp-s": (["cmp", "-s", "o", "u"], 1, "", ""),
    "cmp-eof": (["cmp", "o", "q"], 1, "", "cmp: EOF on q"),
    "cmp-missing": (["cmp", "o", "nothing"], 2, "", "nothing"),
    "diff-same": (["diff", "t", "t"], 0, "", ""),
    "diff": (["diff", "o", "p"], 1, "2c2\n< c\n---\n> d\n", ""),
    "diff-e": (["diff", "-e", "o", "p"], 1, "2c\nd\n.\n", ""),
    "diff-h": (["diff", "-h", "o", "p"], 1, "2,$c2,$\n< c\n---\n> d\n", ""),     # diffh.c: the change reaches the end
    "diff-missing": (["diff", "o", "nothing"], 2, "", "diff: nothing: No such file or directory"),
    "expr-mul": (["expr", "100000", "*", "3", "+", "2"], 0, "300002\n", ""),
    "expr-match": (["expr", "hello", ":", "h\\(.*\\)o"], 0, "ell\n", ""),
    "expr-rel": (["expr", "7", "%", "3", "=", "1"], 0, "1\n", ""),
    "expr-zero": (["expr", "3", "-", "3"], 1, "0\n", ""),
    "expr-bad": (["expr", "1", "+"], 2, "", "syntax error"),
    "basename": (["basename", "/usr/src/x.c"], 0, "x.c\n", ""),
    "basename-suffix": (["basename", "/usr/src/x.c", ".c"], 0, "x\n", ""),
    "basename-plain": (["basename", "a_very_long_file_name_of_more_than_14"], 0,
                       "a_very_long_file_name_of_more_than_14\n", ""),
    "basename-none": (["basename"], 1, "\n", ""),
}


@pytest.mark.parametrize("name", CASES)
def test_call(system, tmp_path, name):
    argv, status, out, err = CASES[name]
    cmdutil.case(system, tmp_path, argv, status, out, err,
                 contents=dict(F, p="b\nd\n", q="b\n", blank="a\n\n\n\nb\n"))


# tr and tee read their standard input
@pytest.mark.parametrize("args, data, out", [
    (["a-c", "A-C"], T, T.replace("a", "A").replace("b", "B").replace("c", "C")),
    (["-d", "aeiou"], T, "".join(c for c in T if c not in "aeiou")),
    (["-s", "l", "l"], "hello  all\n", "helo  al\n"),
    (["-cs", "A-Za-z", "\\012"], "one, two;three\n", "one\ntwo\nthree\n"),
])
def test_tr(system, tmp_path, args, data, out):
    cmdutil.case(system, tmp_path, ["tr"] + args, 0, out, stdin=data)


def test_tr_error(system, tmp_path):
    got = system.run(tmp_path, ["tr", "a", "b"], stdin="")
    assert (got.status, got.out) == (0, ""), got
    got = system.sh(tmp_path, "tr a b <nothing")
    assert got.status == 1 and "nothing" in got.err, got


def test_tee(system, tmp_path):
    cmdutil.case(system, tmp_path, ["tee", "a", "b"], 0, T, stdin=T)
    assert cmdutil.read(tmp_path, "a") == T and cmdutil.read(tmp_path, "b") == T
    cmdutil.case(system, tmp_path, ["tee", "-a", "a"], 0, "more\n", stdin="more\n")
    assert cmdutil.read(tmp_path, "a") == T + "more\n"
    cmdutil.case(system, tmp_path, ["tee"], 0, "x\n", stdin="x\n")
    cmdutil.case(system, tmp_path, ["tee", "/nonexistent/x"], 0, "y\n", "tee: cannot open /nonexistent/x", stdin="y\n")


def test_od(system, tmp_path):
    """words are read in the byte order of the machine: "ab" is 0x6162, big-endian"""
    cmdutil.files(tmp_path, {"w": b"abcd\n\001"})
    got = system.run(tmp_path, ["od", "-x", "w"])
    assert got.out == "0000000  6162 6364 0a01\n0000006\n", got
    got = system.run(tmp_path, ["od", "w"])
    assert got.out == "0000000  060542 061544 005001\n0000006\n", got
    got = system.run(tmp_path, ["od", "-c", "w"])
    assert got.out.splitlines()[0].split() == ["0000000", "a", "b", "c", "d", "\\n", "001"], got
    got = system.run(tmp_path, ["od", "-d", "w", "+4"])
    assert got.out.splitlines()[0].split() == ["0000004", "02561"], got
    got = system.run(tmp_path, ["od", "nothing"])
    assert "nothing" in got.err and got.out == "", got


def test_ed(system, tmp_path):
    cmdutil.files(tmp_path, {"f": T})
    got = system.run(tmp_path, ["ed", "-", "f"], stdin="1,$s/the/a/\nw\nq\n")
    assert got.status == 0 and cmdutil.read(tmp_path, "f") == "a quick brown fox\njumps over\na lazy dog\nThe end\n", got
    got = system.run(tmp_path, ["ed", "-", "f"], stdin="/jumps/p\ng/o/p\n$=\nq\n")
    assert got.out == "jumps over\na quick brown fox\njumps over\na lazy dog\n4\n", got
    got = system.run(tmp_path, ["ed", "-", "f"], stdin="2d\n1a\nnew line\n.\n,p\nw g\nq\n")
    assert cmdutil.read(tmp_path, "g") == "a quick brown fox\nnew line\na lazy dog\nThe end\n", got
    got = system.run(tmp_path, ["ed", "-", "f"], stdin="99p\nq\n")
    assert got.out.startswith("?"), got


def test_ed_new_file_and_size(system, tmp_path):
    got = system.run(tmp_path, ["ed", "new"], stdin="a\nx\ny\n.\nw\nq\n")
    assert got.status == 0 and got.out == "?new\n4\n" and cmdutil.read(tmp_path, "new") == "x\ny\n", got


# ---- boundaries

LONG = "".join("line %d of the big file\n" % i for i in range(1, 6001))        # 154,893 bytes


def test_files_over_64k(system, tmp_path):
    cmdutil.files(tmp_path, {"big": LONG, "changed": LONG.replace("line 5000 ", "LINE ")})
    assert system.run(tmp_path, ["wc", "big"]).out == "    6000   36000  154893 big\n"
    assert system.run(tmp_path, ["grep", "-n", "line 5999 ", "big"]).out == "5999:line 5999 of the big file\n"
    assert system.run(tmp_path, ["sed", "-n", "$=", "big"]).out == "6000\n"
    assert system.run(tmp_path, ["tail", "-2", "big"]).out == "line 5999 of the big file\nline 6000 of the big file\n"
    got = system.run(tmp_path, ["cmp", "big", "changed"])
    assert got.out == "big changed differ: char %d, line 5000\n" % (LONG.index("line 5000 ") + 1), got
    got = system.sh(tmp_path, "sort -r big >s; wc s; head -1 s; cat big | tail -1; cat big | wc -c\n")
    assert got.out == "    6000   36000  154893 s\nline 999 of the big file\nline 6000 of the big file\n  154893\n", got


def test_tail_of_a_long_pipe(system, tmp_path):
    """more than the 16,384 bytes tail keeps"""
    cmdutil.files(tmp_path, {"big": LONG})
    got = system.sh(tmp_path, "cat big | tail -3\n")
    assert got.out == "".join("line %d of the big file\n" % i for i in (5998, 5999, 6000)), got


def test_diff_too_big(system, tmp_path):
    """diff of 2.11BSD holds both files in 64 KB: 6,000 lines are too many, and it says so"""
    cmdutil.files(tmp_path, {"big": LONG, "changed": LONG.replace("line 5000 ", "LINE ")})
    got = system.run(tmp_path, ["diff", "big", "changed"])
    assert got.status == 1 and "files too big, try -h" in got.err, got
    got = system.run(tmp_path, ["diff", "-h", "big", "changed"], timeout=100)
    assert got.out == "5000c5000\n< line 5000 of the big file\n---\n> LINE of the big file\n", got


def test_counts_over_16_bits(system, tmp_path):
    cmdutil.files(tmp_path, {"many": "x\n" * 40000, "most": "x\n" * 30000})
    # uniq of 2.11BSD counts in an int (16 bits, as on the PDP-11), wc in a long
    assert system.run(tmp_path, ["uniq", "-c", "most"]).out == "30000 x\n"
    assert system.run(tmp_path, ["wc", "-l", "many"]).out == "   40000 many\n"
    assert system.run(tmp_path, ["expr", "40000", "+", "40000"]).out == "80000\n"


def test_empty_files(system, tmp_path):
    cmdutil.files(tmp_path, {"e": ""})
    for argv in (["cat", "e"], ["sort", "e"], ["uniq", "e"], ["head", "e"], ["tail", "e"], ["sed", "p", "e"],
                 ["cmp", "e", "e"], ["diff", "e", "e"]):
        got = system.run(tmp_path, argv)
        assert (got.status, got.out, got.err) == (0, "", ""), (argv, got)
    assert system.run(tmp_path, ["wc", "e"]).out == "       0       0       0 e\n"
