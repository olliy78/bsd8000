"""Directory functions, getpwent and getgrent, popen and system of the libc of 2.11BSD (plan M1.6): popen and system run
the shell of the tree from /bin."""
import pytest

import libccmd
import libcutil

pytestmark = pytest.mark.system

# /etc/master.passwd: name:password:uid:gid:class:change:expire:gecos:directory:shell
PASSWD = ("root:*:0:1::0:0:System Administrator:/:/bin/sh\ndaemon:*:1:31::0:0:Owner of many processes:/root:\n"
          "tester:*:100:20:staff:0:0:Tester,Room 1:/w:/bin/csh\n")
GROUP = "wheel:*:0:root,tester\nstaff:*:20:tester\nempty:*:31:\n"
USERS = [" root:0:1:System Administrator:/:/bin/sh", " daemon:1:31:Owner of many processes:/root:",
         " tester:100:20:Tester,Room 1:/w:/bin/csh"]


def expected():
    names = sorted("file%d%s" % (i, "." * (i % 40)) for i in range(120))
    out = ["mkdir 0", "opendir 1", "entries 122 names %d" % (sum(map(len, names)) + 3), "seekdir 1",
           "scandir 120 %s %s %s" % (names[0], names[1], names[-1]), "getwd /w/dir/sub"]
    out += USERS + [USERS[2], " none", USERS[0], " none"]
    out += ["wheel 0: root tester", "staff 20: tester", "empty 31:", "staff 20", "gid 0 wheel"]
    out += ["from system", "system 0", "status 7", "signal 9", "popen got one", "popen got two", "pclose 0", "pclose 0",
            "sorted a line", "sorted b line", "sorted c line", "count    30000", "end"]
    return "\n".join(out) + "\n"


@pytest.fixture(scope="module")
def cmds(tmp_path_factory):
    c = libccmd.Commands(tmp_path_factory.mktemp("sys"))
    for name in ("sh", "echo", "sort", "wc", "kill"):
        c.build(name)
    return c


def check(cmds, program, tmp_path):
    etc = tmp_path / "etc"
    etc.mkdir()
    (etc / "master.passwd").write_text(PASSWD)
    (etc / "group").write_text(GROUP)
    work = tmp_path / "w"
    work.mkdir()
    status, out = libcutil.run(program, work, mounts={"/etc": str(etc), "/bin": cmds.bin}, timeout=120)
    assert status == 0, (status, out[-2000:])
    libcutil.same(out, expected())


def test_directories_users_shells(cmds, tmp_path):
    check(cmds, cmds.lib.program("dirpw", {"dirpw.c": libcutil.text("dirpw.c")}), tmp_path)


@pytest.mark.parametrize("source, edit", [
    ("gen/getpwent.c", ("_pw_passwd.pw_uid = atoi(cp);", "_pw_passwd.pw_uid = atoi(cp) + 1;")),
    ("gen/system.c", ("return(pid == -1 ? -1 : pstat.w_status);", "return(0);")),
], ids=["getpwent", "system"])
def test_counter(cmds, tmp_path, source, edit):
    lib = libcutil.Libc(tmp_path / "libc", edits={source: [edit]})
    path = lib.program("dirpw", {"dirpw.c": libcutil.text("dirpw.c")})
    with pytest.raises(AssertionError):
        check(cmds, path, tmp_path)
