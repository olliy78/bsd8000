// 2.11BSD interface: the table of the calls of sys/sys/init_sysent.c, the way into the kernel and back (pdp/trap.c
// syscall()), and the calls about identity, time, limits and the system (kern_prot.c, kern_time.c, kern_resource.c,
// kern_sysctl.c).
#include "bsd.h"

#include <algorithm>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <sys/time.h>
#include <unistd.h>

namespace bsd {

Local L;

Local::Local() {
    for (auto& g : groups) g = NOGROUP;
    groups[0] = 1;
    for (auto& r : rlim) r[0] = r[1] = 0x7FFFFFFF;
    strcpy(login, "root");
}

BsdShared& sh() { return shm->bsd; }
BsdProc& proc_of(int slot) { return shm->bsd.proc[slot]; }
BsdProc& me() { return shm->bsd.proc[P->slot]; }

int slot_of(uint16_t pid) {
    for (int i = 0; i < NPROC_TAB; i++)
        if (shm->proc[i].used && !shm->proc[i].xstat_set && shm->proc[i].pid == pid) return i;
    return -1;
}

bool suser(Ret& r) { return P->euid == 0 || r.fail(EPERM_); }

bool groupmember(uint16_t gid) {
    for (int i = 0; i < NGROUPS && L.groups[i] != NOGROUP; i++)
        if (L.groups[i] == gid) return true;
    return false;
}

bool copyin(uint16_t addr, void* buf, unsigned n, Ret& r) { return gread(addr, buf, n) || r.fail(EFAULT_); }
bool copyout(uint16_t addr, const void* buf, unsigned n, Ret& r) { return gwrite(addr, buf, n) || r.fail(EFAULT_); }

int fetch_string(uint16_t addr, std::string& s, size_t max) {
    s.clear();
    for (;;) {
        uint8_t c;
        if (!gread(addr++, &c, 1)) return EFAULT_;
        if (!c) return 0;
        if (s.size() >= max) return ENAMETOOLONG_;
        s += char(c);
    }
}

NameLock::NameLock() {
    if (pthread_mutex_lock(&sh().names) == EOWNERDEAD) pthread_mutex_consistent(&sh().names);
}

void NameLock::release() {
    if (held) pthread_mutex_unlock(&sh().names);
    held = false;
}

void init_first(bool private_run) {
    BsdShared& s = sh();
    pthread_mutexattr_t attr;
    pthread_mutexattr_init(&attr);
    pthread_mutexattr_setpshared(&attr, PTHREAD_PROCESS_SHARED);
    pthread_mutexattr_setrobust(&attr, PTHREAD_MUTEX_ROBUST);
    pthread_mutex_init(&s.names, &attr);
    BsdProc& b = s.proc[0];
    b.pgrp = shm->proc[0].pid;
    b.ignore = sigbit(URG) | sigbit(CHLD) | sigbit(IO) | sigbit(WINCH) | sigbit(INFO);      // siginit()
    for (int n : {INT, QUIT}) {             // ignored by whoever started m8krun
        struct sigaction a;
        if (sigaction(n, nullptr, &a) == 0 && a.sa_handler == SIG_IGN) {
            b.ignore |= sigbit(n);
            L.handler[n] = 1;
        }
    }
    strcpy(s.hostname, "bsd8000");
    s.hostnamelen = 7;
    s.boottime = now_sec(nullptr);
    (void)private_run;
    tty_setup(b.pgrp);
}

uint32_t now_sec(uint32_t* usec) {
    struct timespec ts = {};
    clock_gettime(CLOCK_REALTIME, &ts);
    if (usec) *usec = opt.have_time ? 0 : uint32_t(ts.tv_nsec / (1000000000 / HZ)) * (1000000 / HZ);
    return opt.have_time ? uint32_t(opt.fixed_time) : uint32_t(ts.tv_sec);
}

void tick() {                                   // one clock tick of guest instructions: the virtual timers
    for (int i = 0; i < 2; i++)
        if (L.it_value[i] && --L.it_value[i] == 0) {
            L.it_value[i] = L.it_interval[i];
            post(P->slot, i ? PROF : VTALRM);
        }
}

namespace {

// ------------------------------------------------------------------------------------------------------ the table
enum Group { G_NOSYS, G_FILE, G_PROC, G_SIG, G_IOCTL, G_SYS, G_ERR };
struct Call {
    unsigned num;
    const char* name;                       // the routine in init_sysent.c
    int narg;                               // words copied from the stack
    Group group;
    int error;                              // G_ERR: what the call returns
};
#define F(n, name, narg) {n, name, narg, G_FILE, 0}
#define Pr(n, name, narg) {n, name, narg, G_PROC, 0}
#define Si(n, name, narg) {n, name, narg, G_SIG, 0}
#define Sy(n, name, narg) {n, name, narg, G_SYS, 0}
#define Er(n, name, narg, e) {n, name, narg, G_ERR, e}
#define No(n, name, narg) {n, name, narg, G_NOSYS, 0}
const Call CALLS[] = {
    Pr(1, "rexit", 1), Pr(2, "fork", 0), F(3, "read", 3), F(4, "write", 3), F(5, "open", 3), F(6, "close", 1),
    Pr(7, "wait4", 4), F(9, "link", 2), F(10, "unlink", 1), Pr(11, "execv", 2), F(12, "chdir", 1), F(13, "fchdir", 1),
    F(14, "mknod", 3), F(15, "chmod", 2), F(16, "chown", 3), F(17, "chflags", 2), F(18, "fchflags", 2), F(19, "lseek", 4),
    Sy(20, "getpid", 0), Er(21, "smount", 3, EPERM_), Er(22, "umount", 1, EPERM_), Sy(23, "__sysctl", 6),
    Sy(24, "getuid", 0), Sy(25, "geteuid", 0), Er(26, "ptrace", 4, EINVAL_), Sy(27, "getppid", 0), F(28, "statfs", 2),
    F(29, "fstatfs", 2), F(30, "getfsstat", 3), Si(31, "sigaction", 4), Si(32, "sigprocmask", 3), F(33, "saccess", 2),
    Si(34, "sigpending", 1), Si(35, "sigaltstack", 2), F(36, "sync", 0), Si(37, "kill", 2), F(38, "stat", 2),
    Sy(39, "getlogin", 2), F(40, "lstat", 2), F(41, "dup", 1), F(42, "pipe", 0), Sy(43, "setlogin", 1),
    Sy(44, "profil", 4), Sy(45, "setuid", 1), Sy(46, "seteuid", 1), Sy(47, "getgid", 0), Sy(48, "getegid", 0),
    Sy(49, "setgid", 1), Sy(50, "setegid", 1), Er(52, "phys", 3, EPERM_), Sy(53, "lock", 1),
    {54, "ioctl", 4, G_IOCTL, 0}, Er(55, "reboot", 1, EPERM_), Si(56, "sigwait", 2), F(57, "symlink", 2),
    F(58, "readlink", 3), Pr(59, "execve", 3), F(60, "umask", 1), F(61, "chroot", 1), F(62, "fstat", 2),
    F(65, "pselect", 6), Pr(66, "vfork", 0), Pr(69, "sbrk", 1), Sy(76, "vhangup", 0), Sy(79, "getgroups", 2),
    Sy(80, "setgroups", 2), Pr(81, "getpgrp", 1), Pr(82, "setpgrp", 2), Sy(83, "setitimer", 3), Sy(86, "getitimer", 2),
    Sy(89, "getdtablesize", 0), F(90, "dup2", 2), F(92, "fcntl", 3), F(93, "select", 5), F(95, "fsync", 1),
    Sy(96, "setpriority", 3), Er(97, "nonet", 0, EPROTONOSUPPORT_), Sy(100, "getpriority", 2), Si(103, "sigreturn", 1),
    Si(107, "sigsuspend", 1), Si(112, "sigstack", 2), Sy(116, "gettimeofday", 2), Sy(117, "getrusage", 2),
    F(120, "readv", 3), F(121, "writev", 3), Er(122, "settimeofday", 2, EPERM_), F(123, "fchown", 3),
    F(124, "fchmod", 2), F(128, "rename", 2), F(129, "truncate", 3), F(130, "ftruncate", 3), F(131, "flock", 2),
    Er(135, "nonet", 0, EPROTONOSUPPORT_), F(136, "mkdir", 2), F(137, "rmdir", 1), F(138, "utimes", 2),
    Er(140, "adjtime", 2, EPERM_), Sy(144, "getrlimit", 2), Sy(145, "setrlimit", 2), Si(146, "killpg", 2),
    Er(148, "setquota", 2, EINVAL_), Er(149, "qquota", 4, EINVAL_), Er(152, "nostk", 0, EINVAL_),
    No(153, "fetchi", 1), Er(154, "ucall", 4, EPERM_), No(155, "fperr", 0),
};
#undef F
#undef Pr
#undef Si
#undef Sy
#undef Er
#undef No
constexpr unsigned NSYSENT = 156;

const Call* find(unsigned n) {
    for (auto& c : CALLS)
        if (c.num == n) return &c;
    return nullptr;
}

const char* errname(int e) {
    switch (e) {
    case EPERM_: return "EPERM";
    case EINVAL_: return "EINVAL";
    case EPROTONOSUPPORT_: return "EPROTONOSUPPORT";
    default: return "?";
    }
}

// --------------------------------------------------------------------------------------------------- identity
void ids_changed() {
    me().uid = P->euid;
    me().ruid = P->uid;
    P->egid = L.groups[0];
}

void put_tv(uint8_t* p, uint32_t sec, uint32_t usec) {
    put32(p, sec);
    put32(p + 4, usec);
}

void get_timer(int which, uint8_t out[16]) {
    if (which == 0) {                       // ITIMER_REAL: whole seconds, as in the kernel
        struct itimerval h = {};
        getitimer(ITIMER_REAL, &h);
        put_tv(out, uint32_t(h.it_interval.tv_sec), 0);
        put_tv(out + 8, uint32_t(h.it_value.tv_sec + (h.it_value.tv_usec ? 1 : 0)), 0);
    } else {
        put_tv(out, L.it_interval[which - 1] / HZ, 0);
        put_tv(out + 8, L.it_value[which - 1] / HZ, 0);
    }
}

void do_setitimer(const Args& a, Ret& r) {
    if (a[0] > 2) {
        r.err = EINVAL_;
        return;
    }
    uint8_t in[16];
    if (a[1] && !copyin(a[1], in, 16, r)) return;
    if (a[2]) {
        uint8_t old[16];
        get_timer(a[0], old);
        if (!copyout(a[2], old, 16, r)) return;
    }
    if (!a[1]) return;
    uint32_t isec = get32(in) + (get32(in + 4) ? 1 : 0), vsec = get32(in + 8) + (get32(in + 12) ? 1 : 0);
    if (a[0] == 0) {
        struct itimerval h = {};
        h.it_interval.tv_sec = int32_t(isec);
        h.it_value.tv_sec = int32_t(vsec);
        if (setitimer(ITIMER_REAL, &h, nullptr)) r.err = EINVAL_;
    } else {
        L.it_interval[a[0] - 1] = isec * HZ;
        L.it_value[a[0] - 1] = vsec * HZ;
    }
}

void do_rusage(int who, uint16_t addr, Ret& r) {
    if (who != 0 && who != -1) {
        r.err = EINVAL_;
        return;
    }
    uint32_t ut = who ? L.cutime : P->utime, st = who ? L.cstime : 0;
    uint8_t b[76] = {};
    put_tv(b, ut / HZ, ut % HZ * (1000000 / HZ));
    put_tv(b + 8, st / HZ, st % HZ * (1000000 / HZ));
    put32(b + 16 + 4 * 12, who ? L.cnsignals : L.nsignals);        // ru_nsignals
    copyout(addr, b, sizeof b, r);
}

// getpriority(), setpriority(): which processes
std::vector<int> select_procs(int which, int who) {
    std::vector<int> v;
    for (int i = 0; i < NPROC_TAB; i++) {
        ProcEnt& e = shm->proc[i];
        if (!e.used || e.xstat_set) continue;
        BsdProc& b = proc_of(i);
        if ((which == 0 && (who ? e.pid == who : i == P->slot)) || (which == 1 && b.pgrp == (who ? who : me().pgrp)) ||
            (which == 2 && b.uid == (who ? uint16_t(who) : P->euid)))
            v.push_back(i);
    }
    return v;
}

// ------------------------------------------------------------------------------------------------------- sysctl
void do_sysctl(const Args& a, Ret& r) {
    uint16_t namep = a[0], namelen = a[1], oldp = a[2], oldlenp = a[3], newp = a[4], newlen = a[5];
    if (newp && !suser(r)) return;
    if (namelen > 12 || namelen < 2) {
        r.err = EINVAL_;
        return;
    }
    uint8_t nb[24];
    if (!copyin(namep, nb, 2u * namelen, r)) return;
    int name[12];
    for (int i = 0; i < namelen; i++) name[i] = int16_t(get16(nb + 2 * i));
    uint16_t oldlen = 0;
    if (oldlenp) {
        uint8_t b[2];
        if (!copyin(oldlenp, b, 2, r)) return;
        oldlen = get16(b);
    }
    std::string value;
    enum { RO, INT, STR, LONG } kind = RO;
    auto str = [&](const char* s) { value.assign(s, strlen(s) + 1); };
    auto num = [&](int v) {
        uint8_t b[2];
        put16(b, uint16_t(v));
        value.assign(reinterpret_cast<char*>(b), 2);
    };
    auto lng = [&](uint32_t v) {
        uint8_t b[4];
        put32(b, v);
        value.assign(reinterpret_cast<char*>(b), 4);
    };
    if (name[0] != 1 && name[0] != 6) {             // CTL_KERN, CTL_HW; the others are not there
        r.err = EOPNOTSUPP_;
        return;
    }
    if (namelen != 2) {
        r.err = name[1] == 14 || name[1] == 16 ? EOPNOTSUPP_ : ENOTDIR_;
        return;
    }
    if (name[0] == 1) {
        switch (name[1]) {
        case 1: str("BSD"); break;
        case 2: str("2.11"); break;
        case 3: lng(202610); break;
        case 4: str("2.11 BSD (m8krun)\n"); break;
        case 5: num(96); break;                     // the tables for MAXUSERS 6
        case 6: num(52); break;
        case 7: num(96); break;
        case 8: num(NCARGS_); break;
        case 9: num(0); kind = INT; break;          // securelevel
        case 10:
            value.assign(sh().hostname, size_t(sh().hostnamelen));
            value += '\0';
            kind = STR;
            break;
        case 11: lng(uint32_t(sh().hostid)); kind = LONG; break;
        case 12: {
            uint8_t b[8];
            put16(b, HZ);
            put16(b + 2, 1000000 / HZ);
            put16(b + 4, 0);
            put16(b + 6, HZ);
            value.assign(reinterpret_cast<char*>(b), 8);
            break;
        }
        case 17: num(0); break;
        case 18: num(NGROUPS); break;
        case 19: num(1); break;
        case 20: num(1); break;
        case 21: {
            uint8_t b[8];
            put32(b, sh().boottime);
            put32(b + 4, 0);
            value.assign(reinterpret_cast<char*>(b), 8);
            break;
        }
        case 22: num(32); break;
        case 25: num(HZ); break;
        default:
            r.err = EOPNOTSUPP_;                    // the process, file, inode and text tables among them
            return;
        }
    } else {
        switch (name[1]) {
        case 1: str("z8001"); break;
        case 2: str("m8krun"); break;
        case 3: num(1); break;
        case 4: num(4321); break;
        case 5: lng(4ul << 20); break;
        case 6: lng(3ul << 20); break;
        case 7: num(1024); break;
        default: r.err = EOPNOTSUPP_; return;
        }
    }
    int error = 0;
    if (newp && kind == RO) {
        r.err = EPERM_;
        return;
    }
    if (oldp) {
        if (oldlen < value.size()) error = ENOMEM_;
        else if (!gwrite(oldp, value.data(), unsigned(value.size()))) error = EFAULT_;
    }
    if (oldlenp) {
        uint8_t b[2];
        put16(b, uint16_t(value.size()));
        if (!gwrite(oldlenp, b, 2) && !error) error = EFAULT_;
    }
    if (!error && newp) {
        uint8_t nv[64];
        if (kind == STR) {
            if (newlen >= sizeof sh().hostname) error = EINVAL_;
            else if (!gread(newp, nv, newlen)) error = EFAULT_;
            else {
                memcpy(sh().hostname, nv, newlen);
                sh().hostnamelen = newlen;
            }
        } else if (newlen != (kind == LONG ? 4 : 2)) {
            error = EINVAL_;
        } else if (!gread(newp, nv, newlen)) {
            error = EFAULT_;
        } else if (kind == LONG) {
            sh().hostid = int32_t(get32(nv));
        }
    }
    r.err = error;
    r.one(uint16_t(value.size()));
}

void sys_misc(unsigned n, const Args& a, Ret& r) {
    switch (n) {
    case 20: r.two(P->me().pid, P->me().ppid); break;
    case 23: do_sysctl(a, r); break;
    case 24: r.two(P->uid, P->euid); break;
    case 25: r.one(P->euid); break;
    case 27: r.one(P->me().ppid); break;
    case 39: {                              // getlogin
        uint16_t len = std::min<uint16_t>(a[1], sizeof L.login);
        copyout(a[0], L.login, len, r);
        break;
    }
    case 43: {                              // setlogin
        if (!suser(r)) break;
        std::string s;
        int e = fetch_string(a[0], s, sizeof L.login - 1);
        if (e) {
            r.err = e;
            break;
        }
        memset(L.login, 0, sizeof L.login);
        memcpy(L.login, s.data(), s.size());
        break;
    }
    case 44: P->prof = {a[0], a[1], a[2], a[3]}; break;
    case 45:                                // setuid
        if (a[0] != P->uid && !suser(r)) break;
        P->uid = P->euid = L.svuid = a[0];
        ids_changed();
        break;
    case 46:                                // seteuid
        if (a[0] != P->uid && a[0] != L.svuid && !suser(r)) break;
        P->euid = a[0];
        ids_changed();
        break;
    case 47: r.two(P->gid, L.groups[0]); break;
    case 48: r.one(L.groups[0]); break;
    case 49:                                // setgid
        if (a[0] != P->gid && !suser(r)) break;
        L.groups[0] = P->gid = L.svgid = a[0];
        ids_changed();
        break;
    case 50:                                // setegid
        if (a[0] != P->gid && a[0] != L.svgid && !suser(r)) break;
        L.groups[0] = a[0];
        ids_changed();
        break;
    case 53: suser(r); break;               // lock: nothing is swapped here
    case 76: suser(r); break;               // vhangup: there is no line to hang up
    case 79: {                              // getgroups
        int count = NGROUPS;
        while (count && L.groups[count - 1] == NOGROUP) count--;
        if (a[0] < count) {
            r.err = EINVAL_;
            break;
        }
        uint8_t b[2 * NGROUPS];
        for (int i = 0; i < count; i++) put16(b + 2 * i, L.groups[i]);
        if (copyout(a[1], b, unsigned(2 * count), r)) r.one(uint16_t(count));
        break;
    }
    case 80: {                              // setgroups
        if (!suser(r)) break;
        if (a[0] > NGROUPS) {
            r.err = EINVAL_;
            break;
        }
        uint8_t b[2 * NGROUPS];
        if (!copyin(a[1], b, 2u * a[0], r)) break;
        for (int i = 0; i < NGROUPS; i++) L.groups[i] = i < a[0] ? get16(b + 2 * i) : NOGROUP;
        ids_changed();
        break;
    }
    case 83: do_setitimer(a, r); break;
    case 86: {                              // getitimer
        if (a[0] > 2) {
            r.err = EINVAL_;
            break;
        }
        uint8_t b[16];
        get_timer(a[0], b);
        copyout(a[1], b, 16, r);
        break;
    }
    case 89: r.one(BSD_NOFILE); break;
    case 96: {                              // setpriority
        if (a.i(0) < 0 || a.i(0) > 2) {
            r.err = EINVAL_;
            break;
        }
        int prio = std::max(-20, std::min(20, a.i(2)));
        std::vector<int> v = select_procs(a.i(0), a.i(1));
        if (v.empty()) r.err = ESRCH_;
        for (int i : v) {                   // donice()
            BsdProc& b = proc_of(i);
            if (P->euid && P->uid && P->euid != b.uid && P->uid != b.uid) r.err = EPERM_;
            else if (prio < b.nice && P->euid) r.err = EACCES_;
            else b.nice = prio;
        }
        break;
    }
    case 100: {                             // getpriority
        if (a.i(0) < 0 || a.i(0) > 2) {
            r.err = EINVAL_;
            break;
        }
        std::vector<int> v = select_procs(a.i(0), a.i(1));
        if (v.empty()) {
            r.err = ESRCH_;
            break;
        }
        int low = 21;
        for (int i : v) low = std::min(low, int(proc_of(i).nice));
        r.one(uint16_t(low));
        break;
    }
    case 116: {                             // gettimeofday: the time zone is UTC
        if (a[0]) {
            uint8_t b[8];
            uint32_t usec, sec = now_sec(&usec);
            put_tv(b, sec, usec);
            if (!copyout(a[0], b, 8, r)) break;
        }
        if (a[1]) {
            uint8_t b[4] = {};
            copyout(a[1], b, 4, r);
        }
        break;
    }
    case 117: do_rusage(a.i(0), a[1], r); break;
    case 144: {                             // getrlimit
        if (a[0] >= 6) {
            r.err = EINVAL_;
            break;
        }
        uint8_t b[8];
        put32(b, L.rlim[a[0]][0]);
        put32(b + 4, L.rlim[a[0]][1]);
        copyout(a[1], b, 8, r);
        break;
    }
    case 145: {                             // setrlimit
        if (a[0] >= 6) {
            r.err = EINVAL_;
            break;
        }
        uint8_t b[8];
        if (!copyin(a[1], b, 8, r)) break;
        uint32_t cur = get32(b), max = get32(b + 4);
        if ((cur > L.rlim[a[0]][1] || max > L.rlim[a[0]][1]) && !suser(r)) break;
        L.rlim[a[0]][0] = cur;
        L.rlim[a[0]][1] = max;
        break;
    }
    default: r.err = EINVAL_; break;
    }
}

// nosys (pdp/trap.c): SIGSYS; EINVAL only when the signal is ignored
void nosys(Ret& r) {
    if (L.handler[SYS] == 1) r.err = EINVAL_;
    post(P->slot, SYS);
}

}  // namespace

void print_calls() {
    for (unsigned n = 0; n < NSYSENT; n++) {
        const Call* c = find(n);
        if (!c) printf("%u nosys %d SIGSYS\n", n, n == 0 ? 1 : 0);
        else
            printf("%u %s %d %s\n", n, c->name, c->narg,
                   c->group == G_NOSYS ? "SIGSYS" : c->group == G_ERR ? errname(c->error) : "implemented");
    }
}

void syscall(unsigned n) {
    Z8000& cpu = P->cpu;
    const uint16_t fcw = cpu.fcw;
    if (n == 255) {                             // the emt of the PDP-11: switch the overlay
        const uint16_t old = uint16_t(P->img.curov);
        if (set_overlay(cpu.r(0))) cpu.setR(0, old);
        else psignal(EMT);
        return;
    }
    const Call* c = n < NSYSENT ? find(n) : nullptr;
    Args a;
    Ret r;
    if (c)
        for (int i = 0; i < c->narg; i++) {
            uint16_t w = 0;
            if (!gword(uint16_t(cpu.r(15) + 2 + 2 * i), w)) r.err = EFAULT_;
            a.w[i] = w;
        }
    const char* name = c ? c->name : "nosys";
    if (opt.trace_fd >= 0 && (n == 1 || n == 11 || n == 59))
        dprintf(opt.trace_fd, "%u %s(%04x,%04x,%04x)\n", P->me().pid, name, a[0], a[1], a[2]);
    cpu.fcw = uint16_t(fcw & ~Z8000::F_C);      // fork: the child starts with this
    if (!r.err) {
        switch (c ? c->group : G_NOSYS) {
        case G_NOSYS: nosys(r); break;
        case G_ERR: r.err = c->error; break;
        case G_FILE: sys_file(n, a, r); break;
        case G_PROC: sys_proc(n, a, r); break;
        case G_SIG: sys_sig(n, a, r); break;
        case G_IOCTL: sys_ioctl(a, r); break;
        case G_SYS: sys_misc(n, a, r); break;
        }
    }
    if (r.err == ERESTART_) {                   // the sc is executed again, after the handler
        cpu.pc = uint16_t(cpu.pc - 2);
        cpu.fcw = fcw;
    } else if (r.err > 0) {
        cpu.setR(2, uint16_t(r.err));
        cpu.fcw = uint16_t(cpu.fcw | Z8000::F_C);
    } else if (r.err == 0) {
        cpu.setR(2, r.v1);
        if (r.has2) cpu.setR(3, r.v2);
    }
    if (opt.trace_fd >= 0) {
        if (r.err == ERESTART_) dprintf(opt.trace_fd, "%u %s restarts\n", P->me().pid, name);
        else
            dprintf(opt.trace_fd, "%u %s(%04x,%04x,%04x,%04x,%04x,%04x) = %d, %04x,%04x\n", P->me().pid, name, a[0], a[1], a[2],
                    a[3], a[4], a[5], r.err, cpu.r(2), cpu.r(3));
    }
}

}  // namespace bsd
