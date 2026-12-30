// 2.11BSD ioctl() and the terminal (tty.c): sgttyb, tchars, ltchars, local modes, window size, the process group of the
// terminal and job control.  There is one terminal, that of the host; it is only touched when the guest sets something.
#include "bsd.h"

#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

namespace bsd {
namespace {

enum : uint32_t { CBREAK_ = 2, ECHO_ = 8, CRMOD_ = 0x10, RAW_ = 0x20, XTABS_ = 0x400, CRTBS_ = 0x10000,
                  CRTERA_ = 0x40000, CRTKIL_ = 0x04000000, CTLECH_ = 0x10000000 };

constexpr uint16_t T(int n) { return uint16_t('t' << 8 | n); }
constexpr uint16_t F(int n) { return uint16_t('f' << 8 | n); }

void apply(int fd) {                        // the settings of the guest on the host terminal
    BsdTty& s = sh().tty;
    struct termios t;
    if (tcgetattr(fd, &t)) return;
    if (s.flags & RAW_) {
        cfmakeraw(&t);
    } else {
        t.c_lflag |= ICANON | ISIG;
        if (s.flags & CBREAK_) {
            t.c_lflag &= ~ICANON;
            t.c_cc[VMIN] = 1;
            t.c_cc[VTIME] = 0;
        }
        t.c_iflag |= IXON;
        t.c_oflag |= OPOST;
        if (s.flags & CRMOD_) {
            t.c_iflag |= ICRNL;
            t.c_oflag |= ONLCR;
        } else {
            t.c_iflag &= ~ICRNL;
            t.c_oflag &= ~ONLCR;
        }
        if (s.flags & XTABS_) t.c_oflag |= TAB3;
        else t.c_oflag &= ~TAB3;
    }
    if (s.flags & ECHO_) t.c_lflag |= ECHO;
    else t.c_lflag &= ~ECHO;
    auto cc = [&](int i, uint8_t c) { t.c_cc[i] = c == 0377 ? _POSIX_VDISABLE : c; };
    cc(VERASE, s.erase);
    cc(VKILL, s.kill);
    cc(VINTR, s.tc[0]);
    cc(VQUIT, s.tc[1]);
    cc(VSTART, s.tc[2]);
    cc(VSTOP, s.tc[3]);
    if (t.c_lflag & ICANON) cc(VEOF, s.tc[4]);
    cc(VSUSP, s.ltc[0]);
    tcsetattr(fd, TCSADRAIN, &t);
    s.changed = 1;
    shm->tty.changed = 1;                   // tty_restore()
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

// ttioctl(): `d` is the parameter of the command, already copied in
int ttioctl(int fd, uint16_t com, uint8_t* d) {
    BsdTty& t = sh().tty;
    switch (com) {
    case T(1): case T(9): case T(10): case T(16): case T(17): case T(117): case T(118): case T(127): case T(126):
    case T(125): case T(114): case T(103):
        if (t.line == 2)                    // NTTYDISC
            if (int e = tty_check(TTOU, false)) return e;
        break;
    }
    switch (com) {
    case T(0): put16(d, uint16_t(t.line)); break;
    case T(1):
        if (get16(d) != 0 && get16(d) != 2) return ENXIO_;
        t.line = get16(d);
        break;
    case T(2): case T(13): case T(14): break;           // HPCL, EXCL, NXCL
    case T(8):
        d[0] = t.ispeed;
        d[1] = t.ospeed;
        d[2] = t.erase;
        d[3] = t.kill;
        put16(d + 4, uint16_t(t.flags));
        break;
    case T(9): case T(10):
        t.ispeed = d[0];
        t.ospeed = d[1];
        t.erase = d[2];
        t.kill = d[3];
        t.flags = (t.flags & 0xFFFF0000u) | get16(d + 4);
        if (com == T(9)) {
            tcdrain(fd);
            tcflush(fd, TCIFLUSH);
        }
        apply(fd);
        break;
    case T(16): {                                       // FLUSH: FREAD 1, FWRITE 2
        int f = get16(d) & 3;
        tcflush(fd, f == 1 ? TCIFLUSH : f == 2 ? TCOFLUSH : TCIOFLUSH);
        break;
    }
    case T(17): memcpy(t.tc, d, 6); apply(fd); break;
    case T(18): memcpy(d, t.tc, 6); break;
    case T(117): memcpy(t.ltc, d, 6); apply(fd); break;
    case T(116): memcpy(d, t.ltc, 6); break;
    case T(127): t.flags |= uint32_t(get16(d)) << 16; apply(fd); break;
    case T(126): t.flags &= ~(uint32_t(get16(d)) << 16); apply(fd); break;
    case T(125): t.flags = (t.flags & 0xFFFF) | uint32_t(get16(d)) << 16; apply(fd); break;
    case T(124): put16(d, uint16_t(t.flags >> 16)); break;
    case T(119): put16(d, uint16_t(t.pgrp)); break;     // TIOCGPGRP
    case T(118): {                                      // TIOCSPGRP
        int pgrp = int16_t(get16(d));
        int s = pgrp > 0 ? slot_of(uint16_t(pgrp)) : -1;
        if (s >= 0 && proc_of(s).pgrp == pgrp && proc_of(s).uid != P->euid && P->euid && !inferior(s)) return EPERM_;
        t.pgrp = pgrp;
        break;
    }
    case T(115): put16(d, 0); break;                    // OUTQ
    case T(114): return EPERM_;                         // STI: nothing is typed into the terminal of the host
    case T(111): tcflow(fd, TCOOFF); break;
    case T(110): tcflow(fd, TCOON); break;
    case T(104):
        for (int i = 0; i < 4; i++) put16(d + 2 * i, t.winsize[i]);
        break;
    case T(103): {
        bool differs = false;
        for (int i = 0; i < 4; i++) {
            differs = differs || t.winsize[i] != get16(d + 2 * i);
            t.winsize[i] = get16(d + 2 * i);
        }
        if (differs) post_pgrp(t.pgrp, WINCH);
        break;
    }
    case F(127): {                                      // FIONREAD (long)
        int n = 0;
        ioctl(fd, FIONREAD, &n);
        put32(d, uint32_t(n));
        break;
    }
    default: return ENOTTY_;
    }
    return 0;
}

}  // namespace

void tty_setup(int pgrp) {
    BsdTty& t = sh().tty;
    t.pgrp = pgrp;
    t.ispeed = t.ospeed = 13;               // B9600
    t.erase = 0x7F;
    t.kill = 025;
    t.flags = ECHO_ | CRMOD_ | CRTBS_ | CRTERA_ | CRTKIL_ | CTLECH_;
    const uint8_t tc[6] = {003, 034, 021, 023, 004, 0377};
    const uint8_t ltc[6] = {032, 031, 022, 017, 027, 026};
    memcpy(t.tc, tc, 6);
    memcpy(t.ltc, ltc, 6);
    t.winsize[0] = 24;
    t.winsize[1] = 80;
    for (int fd = 0; fd < 3; fd++) {
        struct winsize w;
        if (isatty(fd) && ioctl(fd, TIOCGWINSZ, &w) == 0) {
            t.winsize[0] = w.ws_row;
            t.winsize[1] = w.ws_col;
            t.winsize[2] = w.ws_xpixel;
            t.winsize[3] = w.ws_ypixel;
            break;
        }
    }
}

void tty_winch() {
    BsdTty& t = sh().tty;
    for (int fd = 0; fd < 3; fd++) {
        struct winsize w;
        if (isatty(fd) && ioctl(fd, TIOCGWINSZ, &w) == 0) {
            t.winsize[0] = w.ws_row;
            t.winsize[1] = w.ws_col;
            break;
        }
    }
    post_pgrp(t.pgrp, WINCH);
}

// a process of a background group reads or changes its terminal: its group gets the signal and the call starts again
int tty_check(int sig, bool always) {
    BsdProc& b = me();
    if (L.noctty || b.pgrp == sh().tty.pgrp || !sh().tty.pgrp) return 0;
    bool off = L.vfork_fd >= 0 || (b.ignore & sigbit(sig)) || (b.mask & sigbit(sig)) || L.handler[sig] == 1;
    if (off) return always ? EIO_ : 0;
    if (always && P->me().ppid == 1) return EIO_;
    post_pgrp(b.pgrp, sig);
    int e = interrupted();                  // the default action stops here
    return e ? e : ERESTART_;
}

void sys_ioctl(const Args& a, Ret& r) {
    int fdn = a.i(0);
    if (fdn < 0 || fdn >= BSD_NOFILE || P->fd[fdn].h < 0) {
        r.err = EBADF_;
        return;
    }
    Fd& f = P->fd[fdn];
    if (!f.acc) {
        r.err = EBADF_;
        return;
    }
    uint32_t com = a.l(1);
    uint16_t cmd = uint16_t(com), addr = a[3];
    if (cmd == F(1) || cmd == F(2)) {
        f.cloexec = cmd == F(1);
        return;
    }
    unsigned size = (com >> 16) & 0xFF;
    uint8_t d[256] = {};
    if ((com & 0x80000000u) && size && !copyin(addr, d, size, r)) return;
    int fl = fcntl(f.h, F_GETFL);
    switch (cmd) {
    case F(126):                            // FIONBIO
        fcntl(f.h, F_SETFL, get16(d) ? fl | O_NONBLOCK : fl & ~O_NONBLOCK);
        return;
    case F(125): return;                    // FIOASYNC: there is no SIGIO
    case F(124):                            // FIOSETOWN
        if (f.kind != FD_TTY) r.err = ENOTTY_;
        else sh().tty.pgrp = std::abs(int(int16_t(get16(d))));
        return;
    case F(123):                            // FIOGETOWN
        if (f.kind != FD_TTY) r.err = ENOTTY_;
        else put16(d, uint16_t(sh().tty.pgrp));
        break;
    default:
        if (f.kind == FD_TTY) {
            if (cmd == T(113)) {            // TIOCNOTTY
                L.noctty = true;
                me().pgrp = 0;
            } else {
                r.err = ttioctl(f.h, cmd, d);
            }
        } else if (cmd == F(127) && f.kind == FD_PIPE) {
            int n = 0;
            ioctl(f.h, FIONREAD, &n);
            put32(d, uint32_t(n));
        } else if (cmd == F(127) && f.kind == FD_FILE) {
            struct stat st;
            fstat(f.h, &st);
            off_t at = lseek(f.h, 0, SEEK_CUR);
            put32(d, uint32_t(st.st_size > at ? st.st_size - at : 0));
        } else {
            r.err = f.kind == FD_NULL ? ENODEV_ : ENOTTY_;
        }
    }
    if (!r.err && (com & 0x40000000u) && size) copyout(addr, d, size, r);
}

}  // namespace bsd
