// 2.11BSD signals: kern_sig2.c, kern_sig.c (kill, psignal, issignal, postsig) and the machine part (sendsig, sigreturn
// of pdp/machdep.c) in the form of doc/syscall.md, section 3.
#include "bsd.h"

#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <ctime>
#include <poll.h>
#include <unistd.h>

namespace bsd {
namespace {

enum { P_KILL = 1, P_CORE = 2, P_STOP = 4, P_TTYSTOP = 8, P_IGNORE = 0x10, P_CONT = 0x20 };
const uint8_t PROP[BSD_NSIG] = {
    0, P_KILL, P_KILL, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL | P_CORE,
    P_KILL, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL | P_CORE, P_KILL, P_KILL, P_KILL, P_IGNORE, P_STOP,
    P_STOP | P_TTYSTOP, P_IGNORE | P_CONT, P_IGNORE, P_STOP | P_TTYSTOP, P_STOP | P_TTYSTOP, P_IGNORE, P_KILL, P_KILL,
    P_KILL, P_KILL, P_IGNORE, P_IGNORE, P_KILL, P_KILL};

const uint32_t CANTMASK = sigbit(KILL) | sigbit(STOP);
const uint32_t STOPMASK = sigbit(STOP) | sigbit(TSTP) | sigbit(TTIN) | sigbit(TTOU);

enum { SA_ONSTACK_ = 1, SA_RESTART_ = 2, SA_DISABLE_ = 4, SA_NOCLDSTOP_ = 8 };
constexpr unsigned FRAME = 38;              // signal number, code, pointer; struct sigcontext (32 bytes)
constexpr uint16_t CONDITION = 0x00FC;      // C, Z, S, P/V, DA, H

int lowest(uint32_t m) { return m ? __builtin_ctz(m) + 1 : 0; }

uint32_t deliverable() {
    uint32_t m = P->me().pending.load() & ~me().mask.load();
    if (L.vfork_fd >= 0) m &= ~STOPMASK;    // the parent waits for this process
    return m;
}

void take(int sig) { P->me().pending.fetch_and(~sigbit(sig)); }

// default action of a stop signal: wait for SIGCONT or SIGKILL; the parent hears of it
void stop_self(int sig) {
    BsdProc& b = me();
    if ((PROP[sig] & P_TTYSTOP) && P->me().ppid == 1) return;       // an orphan: ignored
    sigset_t old, open;
    block_signals(&old);
    sigemptyset(&open);
    b.stopsig = sig;
    b.waited = 0;
    b.stopped = 1;
    for (int i = 0; i < NPROC_TAB; i++)
        if (shm->proc[i].used && shm->proc[i].pid == P->me().ppid) {
            if (!proc_of(i).nocldstop) post(i, CHLD);
            if (shm->proc[i].hostpid > 0) ::kill(shm->proc[i].hostpid, SIGUSR1);
        }
    while (!(P->me().pending.load() & (sigbit(CONT) | sigbit(KILL)))) sigsuspend(&open);
    b.stopped = 0;
    sigprocmask(SIG_SETMASK, &old, nullptr);
}

// core(): "<name>.core" with the u area (not laid out yet: zeros), the data and the stack
bool core() {
    if (P->euid != P->uid) return false;
    size_t len = size_t(P->img.udsize) << 8, base = size_t(P->img.db) << 8;
    if (base + len > 65536) len = 65536 - base;
    unsigned s = P->cpu.r(15) & 0xFF00;
    size_t stack = s ? 65536 - s : 0;
    if (1024 + len + stack >= L.rlim[4][0]) return false;
    NameLock lock;
    fs::Node n = fs::resolve(P->exname + ".core", P->cwd, P->root, fs::CREATE);
    if (n.error) return false;
    std::string host = n.exists ? n.elem().host : n.host_new();
    if (n.exists && (n.elem().kind != fs::HOST || fs::is_dir(n.path))) return false;
    int fd = open(host.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, 0644 & ~P->cmask);
    if (fd < 0) return false;
    static const uint8_t u[1024] = {};
    bool ok = write(fd, u, sizeof u) == ssize_t(sizeof u);
    ok = ok && write(fd, P->img.data.data() + base, len) == ssize_t(len);
    ok = ok && write(fd, P->img.data.data() + s, stack) == ssize_t(stack);
    close(fd);
    return ok;
}

void fatalsig(int sig) {
    L.handler[sig] = 0;
    me().ignore &= ~sigbit(sig);
    me().ctch &= ~sigbit(sig);
    me().mask &= ~sigbit(sig);
    post(P->slot, sig);
}

void sendsig(uint16_t handler, int sig, uint32_t returnmask) {
    Z8000& c = P->cpu;
    uint16_t onstack = L.ss_flags & SA_ONSTACK_, n;
    if (L.altstack && !onstack && (L.sigonstack & sigbit(sig))) {
        n = uint16_t(L.ss_base + L.ss_size - FRAME);
        L.ss_flags |= SA_ONSTACK_;
    } else {
        n = uint16_t(c.r(15) - FRAME);
    }
    if (!(L.ss_flags & SA_ONSTACK_)) grow(n >> 12);
    uint8_t f[FRAME];
    put16(f, uint16_t(sig));
    put16(f + 2, 0);                                        // code
    put16(f + 4, uint16_t(n + 6));
    put16(f + 6, onstack);
    put32(f + 8, returnmask);
    put16(f + 12, c.r(15));
    put16(f + 14, c.r(14));
    for (int i = 0; i < 8; i++) put16(f + 16 + 2 * i, c.r(i));
    put16(f + 32, c.pc);
    put16(f + 34, c.fcw & CONDITION);
    put16(f + 36, uint16_t(P->img.curov));
    if ((n & 1) || !gwrite(n, f, FRAME)) {
        fatalsig(ILL);
        return;
    }
    check_warn();
    c.setR(1, handler);
    c.setR(15, n);
    c.pc = L.tramp;
}

void sigreturn(uint16_t scp, Ret& r) {
    uint8_t f[32];
    if ((scp & 1) || !gread(scp, f, sizeof f)) {
        r.err = EFAULT_;
        return;
    }
    uint16_t ps = get16(f + 28);
    const unsigned ov = get16(f + 30);
    if ((ps & ~CONDITION) || ((ov || P->img.overlays) && !set_overlay(ov))) {
        r.err = EINVAL_;
        return;
    }
    r.err = EJUSTRETURN_;
    if (get16(f) & SA_ONSTACK_) L.ss_flags |= SA_ONSTACK_;
    else L.ss_flags &= ~SA_ONSTACK_;
    me().mask = get32(f + 2) & ~CANTMASK;
    Z8000& c = P->cpu;
    c.setR(15, get16(f + 6));
    c.setR(14, get16(f + 8));
    for (int i = 0; i < 8; i++) c.setR(i, get16(f + 10 + 2 * i));
    c.pc = uint16_t(get16(f + 26) & ~1);
    c.fcw = uint16_t((c.fcw & ~CONDITION) | ps);
}

void setsigvec(int sig, uint16_t handler, uint32_t mask, unsigned flags) {
    BsdProc& b = me();
    uint32_t bit = sigbit(sig);
    L.handler[sig] = handler;
    L.sigmask[sig] = mask & ~CANTMASK;
    if (flags & SA_RESTART_) L.sigintr &= ~bit;
    else L.sigintr |= bit;
    if (flags & SA_ONSTACK_) L.sigonstack |= bit;
    else L.sigonstack &= ~bit;
    if (sig == CHLD) b.nocldstop = (flags & SA_NOCLDSTOP_) != 0;
    if (handler == 1 || ((PROP[sig] & P_IGNORE) && handler == 0)) {
        take(sig);                          // never to be seen again
        if (sig != CONT) b.ignore |= bit;
        b.ctch &= ~bit;
    } else {
        b.ignore &= ~bit;
        if (handler == 0) b.ctch &= ~bit;
        else b.ctch |= bit;
    }
}

void sigaction_(const Args& a, Ret& r) {
    L.tramp = a[0];
    int sig = a.i(1);
    uint16_t nsa = a[2], osa = a[3];
    if (sig <= 0 || sig >= BSD_NSIG || (nsa && (sig == KILL || sig == STOP))) {
        r.err = EINVAL_;
        return;
    }
    uint8_t in[8];
    if (nsa && !copyin(nsa, in, 8, r)) return;
    if (osa) {
        uint8_t out[8];
        uint32_t bit = sigbit(sig);
        put16(out, L.handler[sig]);
        put32(out + 2, L.sigmask[sig]);
        unsigned flags = 0;
        if (L.sigonstack & bit) flags |= SA_ONSTACK_;
        if (!(L.sigintr & bit)) flags |= SA_RESTART_;
        if (me().nocldstop) flags |= SA_NOCLDSTOP_;
        put16(out + 6, uint16_t(flags));
        if (!copyout(osa, out, 8, r)) return;
    }
    if (nsa) setsigvec(sig, get16(in), get32(in + 2), get16(in + 6));
}

bool cansignal(int slot, int sig) {
    BsdProc& q = proc_of(slot);
    if (P->euid == 0 || P->uid == q.ruid || P->euid == q.ruid || P->uid == q.uid || P->euid == q.uid) return true;
    if (sig != CONT) return false;
    uint16_t pid = shm->proc[slot].ppid;    // a descendant
    for (int hops = 0; hops < NPROC_TAB; hops++) {
        if (pid == P->me().pid) return true;
        int s = slot_of(pid);
        if (s < 0) break;
        pid = shm->proc[s].ppid;
    }
    return false;
}

int killpg1(int sig, int pgrp, bool all) {
    int found = 0, error = 0;
    if (!all && pgrp == 0) {
        pgrp = me().pgrp;
        if (pgrp == 0) return ESRCH_;
    }
    bool self = false;
    for (int i = 0; i < NPROC_TAB; i++) {
        ProcEnt& e = shm->proc[i];
        if (!e.used || e.xstat_set || (!all && proc_of(i).pgrp != pgrp) || (all && i == P->slot)) continue;
        if (!cansignal(i, sig)) {
            if (!all) error = EPERM_;
            continue;
        }
        found++;
        if (i == P->slot) self = true;
        else if (sig) post(i, sig);
    }
    if (self && sig) post(P->slot, sig);    // last: the others have it when this process stops or dies
    return error ? error : found ? 0 : ESRCH_;
}

}  // namespace

void post(int slot, int sig) {
    if (sig <= 0 || sig >= BSD_NSIG) return;
    ProcEnt& e = shm->proc[slot];
    if (!e.used || e.xstat_set) return;
    BsdProc& b = proc_of(slot);
    uint32_t bit = sigbit(sig);
    if (b.ignore & bit) return;
    bool dflt = !(b.mask & bit) && !(b.ctch & bit);
    unsigned prop = PROP[sig];
    if (prop & P_CONT) e.pending.fetch_and(~STOPMASK);
    if (prop & P_STOP) {
        if ((prop & P_TTYSTOP) && e.ppid == 1 && dflt) return;
        e.pending.fetch_and(~sigbit(CONT));
    }
    e.pending.fetch_or(bit);
    if (e.hostpid == getpid()) attention = 1;
    else if (e.hostpid > 0) ::kill(e.hostpid, SIGUSR1);
}

void post_pgrp(int pgrp, int sig) {
    if (!pgrp) return;
    for (int i = 0; i < NPROC_TAB; i++)
        if (shm->proc[i].used && proc_of(i).pgrp == pgrp) post(i, sig);
}

void host_signal(int n) {
    int sig = n == SIGALRM ? ALRM : n == SIGHUP ? HUP : n == SIGTERM ? TERM : 0;
    if (sig && !(me().ignore & sigbit(sig))) P->me().pending.fetch_or(sigbit(sig));
}

// the check of a sleeping call (tsleep with PCATCH): stops happen here, a signal to be taken ends the call
int interrupted() {
    for (;;) {
        int sig = lowest(deliverable());
        if (!sig) return 0;
        uint16_t h = sig == KILL ? 0 : L.handler[sig];
        if ((me().ignore & sigbit(sig)) || h == 1 || (h == 0 && (PROP[sig] & P_IGNORE))) {
            take(sig);
        } else if (h == 0 && (PROP[sig] & P_STOP)) {
            take(sig);
            stop_self(sig);
        } else {
            return L.sigintr & sigbit(sig) ? EINTR_ : ERESTART_;
        }
    }
}

void deliver() {
    for (;;) {
        int sig = lowest(deliverable());
        if (!sig) {
            if (!L.use_oldmask) return;
            me().mask = L.oldmask;
            L.use_oldmask = false;
            continue;
        }
        take(sig);
        if (me().ignore & sigbit(sig)) continue;
        uint16_t h = sig == KILL ? 0 : L.handler[sig];
        if (h == 1) continue;
        if (h == 0) {
            if (PROP[sig] & P_STOP) stop_self(sig);
            else if (!(PROP[sig] & P_IGNORE)) {
                uint16_t status = uint16_t(sig);
                if ((PROP[sig] & P_CORE) && core()) status |= 0200;
                do_exit(status);
            }
            continue;
        }
        uint32_t returnmask = L.use_oldmask ? L.oldmask : me().mask.load();
        L.use_oldmask = false;
        me().mask |= L.sigmask[sig] | sigbit(sig);
        L.nsignals++;
        sendsig(h, sig, returnmask);
    }
}

void exec_reset() {                         // execsigs()
    BsdProc& b = me();
    while (uint32_t c = b.ctch.load()) {
        int sig = lowest(c);
        b.ctch &= ~sigbit(sig);
        if (PROP[sig] & P_IGNORE) {
            if (sig != CONT) b.ignore |= sigbit(sig);
            take(sig);
        }
        L.handler[sig] = 0;
    }
    L.ss_flags = SA_DISABLE_;
    L.ss_size = L.ss_base = 0;
    L.altstack = L.use_oldmask = false;
}

// wait until one of the descriptors is ready, the time is over or a signal ends the call
int block_for(struct pollfd* fds, int n, long long timeout_us, int* ready) {
    struct timespec end = {};
    if (timeout_us >= 0) {
        clock_gettime(CLOCK_MONOTONIC, &end);
        long long ns = end.tv_nsec + timeout_us % 1000000 * 1000;
        end.tv_sec += time_t(timeout_us / 1000000 + ns / 1000000000);
        end.tv_nsec = long(ns % 1000000000);
    }
    sigset_t old;
    block_signals(&old);
    int err = 0, got = 0;
    for (;;) {
        struct timespec left = {};
        if (timeout_us >= 0) {
            clock_gettime(CLOCK_MONOTONIC, &left);
            long long ns = (end.tv_sec - left.tv_sec) * 1000000000ll + end.tv_nsec - left.tv_nsec;
            if (ns < 0) ns = 0;
            left.tv_sec = time_t(ns / 1000000000);
            left.tv_nsec = long(ns % 1000000000);
        }
        if ((err = interrupted())) break;
        got = ppoll(fds, nfds_t(n), timeout_us >= 0 ? &left : nullptr, &old);
        if (got >= 0 || errno != EINTR) break;
    }
    sigprocmask(SIG_SETMASK, &old, nullptr);
    if (ready) *ready = got < 0 ? 0 : got;
    return err;
}

int wait_ready(int h, short events) {
    struct pollfd pf = {h, events, 0};
    return block_for(&pf, 1, -1, nullptr);
}

void sys_sig(unsigned n, const Args& a, Ret& r) {
    BsdProc& b = me();
    switch (n) {
    case 31: sigaction_(a, r); break;
    case 32: {                              // sigprocmask
        uint32_t old = b.mask, set = 0;
        uint8_t buf[4];
        if (a[1]) {
            if (!copyin(a[1], buf, 4, r)) break;
            set = get32(buf);
            if (a.i(0) == 1) b.mask |= set & ~CANTMASK;
            else if (a.i(0) == 2) b.mask &= ~set;
            else if (a.i(0) == 3) b.mask = set & ~CANTMASK;
            else {
                r.err = EINVAL_;
                break;
            }
        }
        if (a[2]) {
            put32(buf, old);
            copyout(a[2], buf, 4, r);
        }
        break;
    }
    case 34: {                              // sigpending
        if (!a[0]) {
            r.err = EINVAL_;
            break;
        }
        uint8_t buf[4];
        put32(buf, P->me().pending);
        copyout(a[0], buf, 4, r);
        break;
    }
    case 35: {                              // sigaltstack: {base, size, flags}
        if (!L.altstack) L.ss_flags |= SA_DISABLE_;
        uint8_t in[6], out[6];
        if (a[0] && !copyin(a[0], in, 6, r)) break;
        if (a[1]) {
            put16(out, L.ss_base);
            put16(out + 2, L.ss_size);
            put16(out + 4, L.ss_flags);
            if (!copyout(a[1], out, 6, r)) break;
        }
        if (!a[0]) break;
        uint16_t flags = get16(in + 4);
        if (flags & SA_DISABLE_) {
            if (L.ss_flags & SA_ONSTACK_) {
                r.err = EINVAL_;
                break;
            }
            L.altstack = false;
            L.ss_flags = flags;
            break;
        }
        if (int16_t(get16(in + 2)) < 128) {
            r.err = ENOMEM_;
            break;
        }
        L.altstack = true;
        L.ss_base = get16(in);
        L.ss_size = get16(in + 2);
        L.ss_flags = flags;
        break;
    }
    case 37: {                              // kill
        int pid = a.i(0), sig = a.i(1);
        if (sig < 0 || sig >= BSD_NSIG) {
            r.err = EINVAL_;
            break;
        }
        if (pid > 0) {
            int s = slot_of(uint16_t(pid));
            if (s < 0) r.err = ESRCH_;
            else if (!cansignal(s, sig)) r.err = EPERM_;
            else if (sig) post(s, sig);
        } else if (pid == -1) {
            r.err = killpg1(sig, 0, true);
        } else {
            r.err = killpg1(sig, -pid, false);
        }
        break;
    }
    case 56: {                              // sigwait
        uint8_t buf[4];
        if (!a[0] || !a[1]) {
            r.err = EINVAL_;
            break;
        }
        if (!copyin(a[0], buf, 4, r)) break;
        uint32_t wanted = get32(buf) | CANTMASK, avail;
        sigset_t old;
        block_signals(&old);
        while (!(avail = wanted & P->me().pending.load())) {
            if (interrupted()) {
                r.err = EINTR_;
                break;
            }
            sigsuspend(&old);
        }
        sigprocmask(SIG_SETMASK, &old, nullptr);
        if (r.err) break;
        if (avail & CANTMASK) {
            r.err = EINTR_;
            break;
        }
        take(lowest(avail));
        uint8_t s[2];
        put16(s, uint16_t(lowest(avail)));
        copyout(a[1], s, 2, r);
        break;
    }
    case 103: sigreturn(a[0], r); break;
    case 107: {                             // sigsuspend
        uint8_t buf[4] = {};
        uint32_t mask = 0;
        if (a[0] && gread(a[0], buf, 4)) mask = get32(buf);
        L.oldmask = b.mask;
        L.use_oldmask = true;
        b.mask = mask & ~CANTMASK;
        sigset_t old;
        block_signals(&old);
        while (!interrupted()) sigsuspend(&old);
        sigprocmask(SIG_SETMASK, &old, nullptr);
        r.err = EINTR_;
        break;
    }
    case 112: {                             // sigstack of 4.3BSD: {sp, onstack}
        uint8_t buf[4], in[4];
        if (a[0] && !copyin(a[0], in, 4, r)) break;
        if (a[1]) {
            put16(buf, L.ss_base);
            put16(buf + 2, L.ss_flags & SA_ONSTACK_);
            if (!copyout(a[1], buf, 4, r)) break;
        }
        if (a[0]) {
            L.ss_base = get16(in);
            L.ss_size = 0;
            L.ss_flags |= get16(in + 2) & SA_ONSTACK_;
            L.altstack = true;
        }
        break;
    }
    case 146: {                             // killpg
        if (a.i(1) < 0 || a.i(1) >= BSD_NSIG) r.err = EINVAL_;
        else r.err = killpg1(a.i(1), a.i(0), false);
        break;
    }
    default: r.err = EINVAL_; break;
    }
}

}  // namespace bsd
