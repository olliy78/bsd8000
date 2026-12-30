// 2.11BSD processes: kern_fork.c, kern_exit.c, kern_exec.c (with #!), sbrk, process groups.
#include "bsd.h"

#include <algorithm>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <ctime>
#include <sys/wait.h>
#include <unistd.h>

namespace bsd {
namespace {

// vfork: the child borrows the data space.  Here it has a copy, which goes back to the waiting parent at exec or exit.
// The mapped overlay is not part of it: it belongs to the u area, of which the child has its own.
struct Lent {
    uint32_t udsize, dsize, ssize;
};

bool write_all(int h, const void* p, size_t n) {
    const char* c = static_cast<const char*>(p);
    while (n) {
        ssize_t w = write(h, c, n);
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return false;
        c += w;
        n -= size_t(w);
    }
    return true;
}

bool read_all(int h, void* p, size_t n) {
    char* c = static_cast<char*>(p);
    while (n) {
        ssize_t r = read(h, c, n);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) return false;
        c += r;
        n -= size_t(r);
    }
    return true;
}

void hand_back(const Image& im) {
    if (L.vfork_fd < 0) return;
    Lent l = {im.udsize, im.dsize, im.ssize};
    if (write_all(L.vfork_fd, &l, sizeof l)) write_all(L.vfork_fd, im.data.data(), im.data.size());
    close(L.vfork_fd);
    L.vfork_fd = -1;
}

void take_back(int h) {
    Lent l;
    static uint8_t data[65536];
    if (read_all(h, &l, sizeof l) && read_all(h, data, sizeof data)) {
        P->img.udsize = l.udsize;
        P->img.dsize = l.dsize;
        P->img.ssize = l.ssize;
        memcpy(P->img.data.data(), data, sizeof data);
        image_map(P->img, opt.em256);
    }
    close(h);
}

void do_fork(bool isvfork, Ret& r) {
    ProcEnt& self = P->me();
    int slot = -1, used = 0, mine = 0;
    uint16_t pid = 0;
    {
        Lock l;
        for (int i = 0; i < NPROC_TAB; i++) {
            if (shm->proc[i].used) {
                used++;
                if (proc_of(i).uid == P->euid) mine++;
            } else if (slot < 0) {
                slot = i;
            }
        }
        if (slot >= 0 && used < NPROC_TREE && (P->euid == 0 || mine <= MAXUPRC)) {
            bool taken = true;
            while (taken) {
                if (++shm->mpid >= 30000) shm->mpid = 100;
                pid = shm->mpid;
                taken = false;
                for (int i = 0; i < NPROC_TAB; i++)
                    taken = taken || (shm->proc[i].used && (shm->proc[i].pid == pid || proc_of(i).pgrp == pid));
            }
            ProcEnt& e = shm->proc[slot];
            e.used = 1;
            e.hostpid = 0;
            e.pid = pid;
            e.ppid = self.pid;
            e.pending = 0;
            e.xstat_set = 0;
            e.utime = e.stime = 0;
            e.text_dev = self.text_dev;
            e.text_ino = self.text_ino;
            e.traced = e.waited = 0;
            BsdProc& b = proc_of(slot);
            const BsdProc& p = me();
            b.pgrp = p.pgrp;
            b.mask = p.mask.load();
            b.ignore = p.ignore.load();
            b.ctch = p.ctch.load();
            b.uid = p.uid;
            b.ruid = p.ruid;
            b.nice = p.nice;
            b.stopped = b.waited = b.stopsig = 0;
            b.nocldstop = p.nocldstop;
            b.utime = b.stime = b.nsignals = 0;
        } else {
            slot = -1;
        }
    }
    int pipes[2] = {-1, -1};
    if (slot >= 0 && isvfork && pipe2(pipes, O_CLOEXEC)) {
        shm->proc[slot].used = 0;
        slot = -1;
    }
    if (slot < 0) {
        r.err = EAGAIN_;
        P->cpu.pc = uint16_t(P->cpu.pc + 2);
        return;
    }
    fflush(nullptr);
    sigset_t old;
    block_signals(&old);
    pid_t h = fork();
    if (h == 0) {                           // child: resumes behind the sc with the pid of the parent
        uint16_t parent = self.pid;
        P->slot = slot;
        P->me().hostpid = getpid();
        P->utime = P->cutime = P->cstime = 0;
        P->start_time = uint32_t(time(nullptr));
        L.cutime = L.cstime = L.cnsignals = L.nsignals = 0;
        L.it_value[0] = L.it_value[1] = L.it_interval[0] = L.it_interval[1] = 0;
        if (L.vfork_fd >= 0) close(L.vfork_fd);     // of a vfork() above: not this process
        L.vfork_fd = -1;
        if (isvfork) {
            close(pipes[0]);
            L.vfork_fd = fcntl(pipes[1], F_DUPFD_CLOEXEC, 220);
            close(pipes[1]);
        }
        alarm(0);
        attention = 1;
        sigprocmask(SIG_SETMASK, &old, nullptr);
        r.one(parent);
        return;
    }
    P->cpu.pc = uint16_t(P->cpu.pc + 2);    // the parent skips the jump of the stub
    if (h < 0) {
        shm->proc[slot].used = 0;
        r.err = EAGAIN_;
    } else {
        shm->proc[slot].hostpid = h;
        r.one(pid);
    }
    if (isvfork) {
        close(pipes[1]);
        if (h > 0) take_back(pipes[0]);     // signals wait, as the parent sleeps in the kernel
        else close(pipes[0]);
    }
    sigprocmask(SIG_SETMASK, &old, nullptr);
}

void do_wait4(const Args& a, Ret& r) {
    int pid = a.i(0), options = a.i(2);
    uint16_t statusp = a[1], usagep = a[3];
    if (pid == 0) pid = -me().pgrp;
    sigset_t old;
    block_signals(&old);
    for (;;) {
        int found = 0, got = -1;
        uint16_t status = 0;
        uint32_t ut = 0, st = 0, ns = 0;
        for (int i = 0; i < NPROC_TAB && got < 0; i++) {
            ProcEnt& e = shm->proc[i];
            BsdProc& b = proc_of(i);
            if (!e.used || e.ppid != P->me().pid || i == P->slot) continue;
            if (pid != -1 && e.pid != pid && b.pgrp != -pid) continue;
            int host = 0;
            pid_t h = e.hostpid > 0 ? waitpid(e.hostpid, &host, e.xstat_set ? 0 : WNOHANG) : 0;
            if (e.xstat_set || h == e.hostpid || (h < 0 && errno == ECHILD)) {
                got = e.pid;
                status = e.xstat_set ? e.xstat : uint16_t(KILL);
                ut = b.utime;
                st = b.stime;
                ns = b.nsignals;
                e.used = 0;
                break;
            }
            found++;
            if (b.stopped && !b.waited && (options & 2)) {          // WUNTRACED
                b.waited = 1;
                got = e.pid;
                status = uint16_t(b.stopsig << 8 | 0177);
                break;
            }
        }
        if (got >= 0) {
            r.one(uint16_t(got));
            L.cutime += ut;
            L.cstime += st;
            L.cnsignals += ns;
            uint8_t buf[76] = {};
            put16(buf, status);
            if (statusp && !copyout(statusp, buf, 2, r)) break;
            if (usagep) {
                memset(buf, 0, sizeof buf);
                put32(buf, ut / HZ);
                put32(buf + 4, ut % HZ * (1000000 / HZ));
                put32(buf + 8, st / HZ);
                put32(buf + 12, st % HZ * (1000000 / HZ));
                put32(buf + 64, ns);
                copyout(usagep, buf, sizeof buf, r);
            }
            break;
        }
        if (!found) {
            r.err = ECHILD_;
            break;
        }
        if (options & 1) {                  // WNOHANG
            r.one(0);
            break;
        }
        if ((r.err = interrupted())) break;
        sigsuspend(&old);
    }
    sigprocmask(SIG_SETMASK, &old, nullptr);
}

// ------------------------------------------------------------------------------------------------------- execve
constexpr unsigned SHSIZE = 32, MAXCOMLEN = 16;

int fetch_vector(uint16_t va, std::vector<std::string>& out, size_t& total) {
    if (!va) return 0;
    for (;;) {
        uint16_t p;
        if (!gword(va, p)) return EFAULT_;
        va = uint16_t(va + 2);
        if (!p) return 0;
        std::string s;
        int e = fetch_string(p, s, NCARGS_);
        if (e) return e == ENAMETOOLONG_ ? E2BIG_ : e;
        total += s.size() + 1;
        if (total >= NCARGS_ - 1) return E2BIG_;
        out.push_back(s);
    }
}

// the first bytes of an executable file, after the checks of execve(); -> errno
int look_at(const std::string& path, fs::Node& n, fs::Stat& st, uint8_t head[SHSIZE], size_t& len) {
    n = fs::resolve(path, P->cwd, P->root, fs::LOOKUP);
    if (n.error) return n.error;
    if (!fs::stat_path(n.path, st)) return ENOENT_;
    if ((st.mode & 0170000) != 0100000 || n.elem().kind != fs::HOST) return EACCES_;
    unsigned bit = P->euid == st.uid ? 0100 : groupmember(st.gid) ? 010 : 1;
    if (!(st.mode & 0111) || (P->euid && !(st.mode & bit))) return EACCES_;
    int fd = open(n.elem().host.c_str(), O_RDONLY | O_NOFOLLOW);
    if (fd < 0) return v7errno(errno);
    memset(head, 0, SHSIZE);
    ssize_t r = read(fd, head, SHSIZE);
    close(fd);
    len = r < 0 ? 0 : size_t(r);
    return 0;
}

void do_execve(uint16_t namep, uint16_t argv, uint16_t envp, Ret& r) {
    std::string path;
    if ((r.err = fetch_string(namep, path, MAXPATHLEN))) return;
    NameLock lock;
    fs::Node n;
    fs::Stat st;
    uint8_t head[SHSIZE];
    size_t len = 0;
    if ((r.err = look_at(path, n, st, head, len))) return;
    std::string interpreter, argument;
    if (len >= 2 && head[0] == '#' && head[1] == '!') {
        uint8_t* end = static_cast<uint8_t*>(memchr(head + 2, '\n', len - 2));
        if (!end) {
            r.err = ENOEXEC_;
            return;
        }
        std::string line(reinterpret_cast<char*>(head + 2), size_t(end - head - 2));
        std::replace(line.begin(), line.end(), '\t', ' ');
        size_t i = line.find_first_not_of(' '), j = line.find(' ', i);
        if (i != std::string::npos) interpreter = line.substr(i, j == std::string::npos ? j : j - i);
        if (j != std::string::npos && line.find_first_not_of(' ', j) != std::string::npos)
            argument = line.substr(line.find_first_not_of(' ', j));
        if ((r.err = look_at(interpreter, n, st, head, len))) return;
    }
    // #! again, a short file or the segmented format of MUTOS: not executable
    if (len < 16 || (head[0] == '#' && head[1] == '!') || (head[0] == 0xE7 && head[1] == 0x07)) {
        r.err = ENOEXEC_;
        return;
    }
    std::vector<std::string> args, env;
    size_t total = 0;
    if ((r.err = fetch_vector(argv, args, total))) return;
    if (argv && (r.err = fetch_vector(envp, env, total))) return;
    if (!interpreter.empty()) {
        std::vector<std::string> a2 = {n.path.back().name.substr(0, MAXCOMLEN)};
        if (!argument.empty()) a2.push_back(argument);
        a2.push_back(path);
        if (args.size() > 1) a2.insert(a2.end(), args.begin() + 1, args.end());
        args = a2;
        path = interpreter;
    }
    Image lent;
    if (L.vfork_fd >= 0) lent = P->img;
    if ((r.err = do_exec(path, args, env))) return;
    lock.release();
    hand_back(lent);
    if (st.mode & 04000) P->euid = st.uid;
    if (st.mode & 02000) L.groups[0] = P->egid = st.gid;
    L.svuid = P->euid;
    L.svgid = L.groups[0];
    me().uid = P->euid;
    exec_reset();
    r.err = EJUSTRETURN_;                   // the registers are those of the new program
}

void do_sbrk(uint16_t a, Ret& r) {
    Image& im = P->img;
    unsigned db = im.db;
    unsigned sp = P->cpu.r(15);
    int n = int((unsigned(a) + 255) >> 8) - int(db);
    if (n < 0) n = 0;
    if ((a > ((db + im.udsize) << 8) && a > uint16_t(sp - 0x200)) || (uint32_t(n) << 8) > L.rlim[2][0]) {
        r.err = ENOMEM_;
        return;
    }
    int d = n - int(im.udsize);
    if (im.dsize != 256 - db || im.ssize != 0) {
        unsigned pg = (unsigned(n) + 15) & ~15u;
        unsigned old = im.dsize;
        if (im.ssize && db + pg + im.ssize + 16 > 256) {
            im.dsize = 256 - db;
            im.ssize = 0;
        } else {
            im.dsize = pg;
        }
        if (im.dsize < old)                 // released pages come back cleared
            memset(&im.data[(db + im.dsize) << 8], 0, size_t(old - im.dsize) << 8);
    }
    if (d > 0) memset(&im.data[(db + im.udsize) << 8], 0, size_t(d) << 8);
    im.udsize = unsigned(n);
    image_map(im, opt.em256);
}

bool inferior(int slot) {
    uint16_t pid = shm->proc[slot].pid;
    for (int hops = 0; hops < NPROC_TAB; hops++) {
        if (pid == P->me().pid) return true;
        int s = slot_of(pid);
        if (s < 0) break;
        pid = shm->proc[s].ppid;
    }
    return false;
}

}  // namespace

void do_exit(uint16_t status) { guest_exit(status); }

void exiting() {
    hand_back(P->img);
    BsdProc& b = me();
    b.utime = P->utime + L.cutime;
    b.stime = L.cstime;
    b.nsignals = L.nsignals + L.cnsignals;
    for (int i = 0; i < NPROC_TAB; i++) {   // stopped children become orphans: SIGHUP and SIGCONT
        ProcEnt& e = shm->proc[i];
        if (e.used && !e.xstat_set && e.ppid == P->me().pid && proc_of(i).stopped) {
            post(i, HUP);
            post(i, CONT);
        }
    }
}

void exited() {
    int s = slot_of(P->me().ppid);
    if (s >= 0) post(s, CHLD);
}

void sys_proc(unsigned n, const Args& a, Ret& r) {
    switch (n) {
    case 1: do_exit(uint16_t((a[0] & 0377) << 8));
    case 2: do_fork(false, r); break;
    case 7: do_wait4(a, r); break;
    case 11: do_execve(a[0], a[1], 0, r); break;
    case 59: do_execve(a[0], a[1], a[2], r); break;
    case 66: do_fork(true, r); break;
    case 69: do_sbrk(a[0], r); break;
    case 81: {                              // getpgrp
        int s = a[0] ? slot_of(a[0]) : P->slot;
        if (s < 0) r.err = ESRCH_;
        else r.one(uint16_t(proc_of(s).pgrp));
        break;
    }
    case 82: {                              // setpgrp
        int s = a[0] ? slot_of(a[0]) : P->slot;
        if (s < 0) r.err = ESRCH_;
        else if (proc_of(s).uid != P->euid && P->euid && !inferior(s)) r.err = EPERM_;
        else proc_of(s).pgrp = a.i(1);
        break;
    }
    default: r.err = EINVAL_; break;
    }
}

}  // namespace bsd
