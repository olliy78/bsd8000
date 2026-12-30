"""m8krun runs programs built by the seed tools on the host."""
import os
import signal
import subprocess
import time

import pytest

import tc

PROGRAMS = {
    "hello": 'main() { printf("hello, world\\n"); return(0); }\n',
    "status": "main(c, v) char **v; { if (c > 2) kill(getpid(), atoi(v[2])); exit(atoi(v[1])); }\n",
    "args": 'main(c, v) char **v; { int i; printf("%d", c); for (i = 1; i < c; i++) printf("[%s]", v[i]); '
            'printf("\\n"); exit(0); }\n',
    "cat": "main(c, v) char **v; { int f, n; char b[512]; f = 0; if (c > 1 && (f = open(v[1], 0)) < 0) { "
           'write(1, "cannot open\\n", 12); exit(1); } while ((n = read(f, b, 512)) > 0) write(1, b, n); exit(0); }\n',
    "loop": "main() { for (;;) ; }\n",
    "time": 'long time(); char *ctime(); main() { long t; t = time(0); printf("%s", ctime(&t)); exit(0); }\n',
    # needs more than 64 KB together: 62000 bytes of data beside the text (two arrays: the seed c0 takes no
    # dimension above 32767)
    "big": 'char lo[31000];\nchar hi[31000];\n'
           'main() { lo[0] = 40; hi[30999] = 2; printf("%d\\n", lo[0] + hi[30999]); exit(0); }\n',
    # instruction and data space: writing at the address of a function changes data, not the function
    "spaces": "f() { return(1234); }\n"
              'main() { int *p, old, r; p = (int *)f; old = *p; *p = 0x7a00; r = f(); *p = old; printf("%d\\n", r); '
              "exit(0); }\n",
}


@pytest.fixture(scope="module")
def programs(seed, tmp_path_factory):
    """-> {name: path}; "name" linked with combined, "name.i" with separate I and D"""
    d = tmp_path_factory.mktemp("m8")
    out = {}
    for name, text in PROGRAMS.items():
        (d / (name + ".c")).write_text(text)
        obj = tc.compile(str(d / (name + ".c")), str(d), seed).path
        for suffix, separate in (("", False), (".i", True)):
            if name == "big" and not separate:
                continue
            out[name + suffix] = tc.link([obj], str(d / (name + suffix)), seed, separate=separate).path
    return out


def m8(program, *args, cwd, options=(), **kw):
    with open(program, "rb") as f:
        magic = f.read(2)
    opts = list(options) + ([] if magic in (b"\xe8\x11", b"\xe8\x31") else ["--em256"])
    kw.setdefault("stdin", subprocess.DEVNULL)
    return subprocess.run([tc.m8krun.program()] + opts + ["-m", "/w=%s" % cwd, "--", program] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120, **kw)


@pytest.mark.parametrize("suffix", ["", ".i"])
def test_hello_status_args(programs, tmp_path, suffix):
    r = m8(programs["hello" + suffix], cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, b"hello, world\n")
    assert m8(programs["status" + suffix], "5", cwd=tmp_path).returncode == 5
    assert m8(programs["status" + suffix], "0", "9", cwd=tmp_path).returncode == 128 + 9
    r = m8(programs["args" + suffix], "a b", "", "c", cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, b"4[a b][][c]\n")


def test_separate_instruction_and_data(programs, tmp_path):
    with open(programs["big.i"], "rb") as f:
        assert f.read(2) == b"\xe8\x11"
    text, data, bss = tc.sizes(programs["big.i"])
    assert bss >= 62000 and text + data + bss > 65536
    r = m8(programs["big.i"], cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, b"42\n")
    r = m8(programs["spaces.i"], cwd=tmp_path)
    assert (r.returncode, r.stdout) == (0, b"1234\n")
    # counter-checks: with one space the write destroys the function, and E811 needs the EM1024 memory model
    assert m8(programs["spaces"], cwd=tmp_path).stdout != b"1234\n"
    r = subprocess.run([tc.m8krun.program(), "--em256", programs["big.i"]], capture_output=True, cwd=tmp_path)
    assert r.returncode == 125


def test_options(programs, tmp_path):
    r = m8(programs["cat"], cwd=tmp_path, stdin=None, input=b"pipe in\n")
    assert (r.returncode, r.stdout) == (0, b"pipe in\n")
    r = m8(programs["loop"], cwd=tmp_path, options=["--max-steps", "3000000"])
    assert r.returncode == 125 and b"step limit" in r.stdout
    assert b"1987" in m8(programs["time"], cwd=tmp_path, options=["--time", "536500000"]).stdout
    m8(programs["hello"], cwd=tmp_path, options=["--trace=%s" % (tmp_path / "trace")])
    assert "write(" in (tmp_path / "trace").read_text()
    h = subprocess.run([tc.m8krun.program(), "--help"], capture_output=True)
    assert h.returncode == 0 and b"--em256" in h.stdout
    assert subprocess.run([tc.m8krun.program(), "--nix"], capture_output=True).returncode == 125
    r = subprocess.run([tc.m8krun.program(), str(tmp_path / "nosuchprogram")], capture_output=True, cwd=tmp_path)
    assert r.returncode == 125 and b"m8krun" in r.stderr


def test_guest_stays_inside_the_mounted_directories(programs, tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("SECRET\n")
    inside = tmp_path / "in"
    inside.mkdir()
    os.symlink(str(secret), inside / "abs")
    os.symlink("../secret", inside / "rel")
    for way in ("abs", "rel", "../secret", str(secret), "../" * 20 + str(secret)[1:]):
        r = m8(programs["cat"], way, cwd=inside)
        assert r.returncode == 1 and b"SECRET" not in r.stdout, (way, r.stdout)
    r = m8(programs["cat"], "/extra/secret", cwd=inside, options=["-m", "/extra=%s" % tmp_path])
    assert r.stdout == b"SECRET\n"


@pytest.mark.system
@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_abort(programs, tmp_path, sig):
    p = subprocess.Popen([tc.m8krun.program(), "--em256", programs["loop"]], cwd=tmp_path, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    try:
        time.sleep(1)
        assert p.poll() is None
        os.killpg(p.pid, sig) if sig == signal.SIGINT else p.send_signal(sig)
        assert p.wait(timeout=30) == 128 + sig
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()


@pytest.mark.system
def test_signal_during_start(programs, tmp_path):
    for n in range(100):
        p = subprocess.Popen([tc.m8krun.program(), "--em256", programs["loop"]], cwd=tmp_path, stdin=subprocess.DEVNULL,
                             start_new_session=True)
        time.sleep(n % 40 * 0.00025)
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            pytest.fail("run %d: m8krun ignored SIGTERM" % n)
        finally:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()


INODES = """extern int errno;
main() {
	char c, n[20]; int i, f, bad;
	bad = 0;
	write(1, "r", 1);
	read(0, &c, 1);
	for (i = 0; i < 300; i++) {
		sprintf(n, "t%d", i);
		if ((f = creat(n, 0600)) >= 0) {
			close(f);
			f = open(n, 2);
		}
		if (f < 0) { bad++; printf("%s: errno %d\\n", n, errno); } else close(f);
	}
	printf("bad %d\\n", bad);
	return (0);
}
"""


@pytest.mark.parametrize("abi", ["mutos", "bsd"])
def test_program_file_replaced_while_it_runs(c1tools, tmp_path, abi):
    """the host may give the inode number of a removed program to a new file, which then was taken for the running
    program (ETXTBSY): cpp and ld failed now and then with "cannot create temp" when a parallel test replaced them"""
    if abi == "bsd":
        program = build_inodes_bsd(tmp_path)
    else:
        (tmp_path / "i.c").write_text(INODES)
        program = str(tmp_path / "i")
        tc.link([tc.compile(str(tmp_path / "i.c"), str(tmp_path), c1tools).path], program, c1tools, separate=True)
    w = tmp_path / "w"
    w.mkdir()
    os.rename(program, w / "i")
    p = subprocess.Popen([tc.m8krun.program(), "--abi", abi, "-m", "/w=%s" % w, "--", "/w/i"], cwd=w,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert p.stdout.read(1) == b"r"
    os.unlink(w / "i")
    assert p.communicate(b"\n", timeout=60)[0] == b"bad 0\n" and p.returncode == 0


def build_inodes_bsd(directory):
    import bsdutil
    text = INODES.replace("extern int errno;", "#include <sys/file.h>\nextern int errno;")
    text = text.replace('sprintf(n, "t%d", i);', 'n[0] = "abcdefghij"[i / 100]; n[1] = "abcdefghij"[i / 10 % 10]; n[2] = "abcdefghij"[i % 10]; n[3] = 0;')
    text = text.replace("creat(n, 0600)", "open(n, O_WRONLY|O_CREAT|O_TRUNC, 0600)").replace("open(n, 2)", "open(n, O_RDWR, 0)")
    text = text.replace('printf("%s: errno %d\\n", n, errno);', "").replace('printf("bad %d\\n", bad);', 'p("bad", (long)bad);')
    (directory / "b").mkdir()
    b = bsdutil.Builder(directory / "b")
    (directory / "b" / "i.c").write_text(text)
    obj = tc.compile(str(directory / "b" / "i.c"), b.dir, b.tools).path
    return tc.link([obj] + b.common, str(directory / "b" / "i"), b.tools, separate=True).path
