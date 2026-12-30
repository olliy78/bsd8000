// The system calls of 2.11BSD PL500 as ported to the Z8001 (doc/syscall.md): m8krun --abi bsd.  Declarations shared by
// the bsd_*.cpp files.
#pragma once
#include "m8krun.h"

#include <csignal>
#include <poll.h>
#include <string>
#include <vector>

namespace bsd {

// errno of 2.11BSD (sys/errno.h).  1..34 are those of V7 and of the host.
enum {
    EPERM_ = 1, ENOENT_, ESRCH_, EINTR_, EIO_, ENXIO_, E2BIG_, ENOEXEC_, EBADF_, ECHILD_, EAGAIN_, ENOMEM_, EACCES_, EFAULT_,
    ENOTBLK_, EBUSY_, EEXIST_, EXDEV_, ENODEV_, ENOTDIR_, EISDIR_, EINVAL_, ENFILE_, EMFILE_, ENOTTY_, ETXTBSY_, EFBIG_,
    ENOSPC_, ESPIPE_, EROFS_, EMLINK_, EPIPE_, EDOM_, ERANGE_, EWOULDBLOCK_,
    EOPNOTSUPP_ = 45, EPROTONOSUPPORT_ = 43, ELOOP_ = 62, ENAMETOOLONG_ = 63, ENOTEMPTY_ = 66, EFTYPE_ = 79
};
constexpr int ERESTART_ = -1, EJUSTRETURN_ = -2;

// signals of 2.11BSD (signal.h)
enum {
    HUP = 1, INT, QUIT, ILL, TRAP, IOT, EMT, FPE, KILL, BUS, SEGV, SYS, PIPE, ALRM, TERM, URG, STOP, TSTP, CONT, CHLD, TTIN,
    TTOU, IO, XCPU, XFSZ, VTALRM, PROF, WINCH, INFO, USR1, USR2
};
inline uint32_t sigbit(int s) { return 1u << (s - 1); }

constexpr unsigned HZ = 50;                 // clock ticks per second
constexpr int NGROUPS = 16, MAXPATHLEN = 256, NAMLEN_MAX = 63, NCARGS_ = 5120, MAXUPRC = 20;
constexpr uint16_t NOGROUP = 65535;

// No name may change between its resolution and its use: a directory that became a symbolic link in between would be
// followed by the host.  All name calls of all processes run one after the other.
struct NameLock {
    bool held = true;
    NameLock();
    ~NameLock() { release(); }
    void release();
};

struct Ret {
    int err = 0;                            // errno, ERESTART_, EJUSTRETURN_
    uint16_t v1 = 0, v2 = 0;                // r2, r3 on success
    bool has2 = false;
    void one(uint16_t a) { v1 = a; }
    void two(uint16_t a, uint16_t b) { v1 = a; v2 = b; has2 = true; }
    void lng(uint32_t v) { two(uint16_t(v >> 16), uint16_t(v)); }
    bool fail(int e) { err = e; return false; }
};
struct Args {                               // the argument words of the call
    uint16_t w[6] = {};
    uint16_t operator[](int i) const { return w[i]; }
    int i(int k) const { return int16_t(w[k]); }
    uint32_t l(int k) const { return uint32_t(w[k]) << 16 | w[k + 1]; }
};

// state of one process (copied by fork)
struct Local {
    uint16_t handler[BSD_NSIG] = {};        // u_signal
    uint32_t sigmask[BSD_NSIG] = {};        // u_sigmask
    uint32_t sigintr = 0, sigonstack = 0, oldmask = 0;
    bool use_oldmask = false;               // SAS_OLDMASK
    bool altstack = false;                  // SAS_ALTSTACK
    uint16_t ss_base = 0, ss_size = 0, ss_flags = 0;
    uint16_t tramp = 0;
    uint16_t groups[NGROUPS];
    uint16_t svuid = 0, svgid = 1;
    char login[16] = {};
    uint32_t rlim[6][2];
    uint32_t cutime = 0, cstime = 0, cnsignals = 0, nsignals = 0;
    uint32_t it_value[2] = {}, it_interval[2] = {};     // ITIMER_VIRTUAL, ITIMER_PROF in ticks
    bool noctty = false;
    int vfork_fd = -1;                      // in a vfork child: the parent waits for the data space at the other end
    Local();
};
extern Local L;

BsdProc& me();
BsdProc& proc_of(int slot);
BsdShared& sh();
int slot_of(uint16_t pid);                  // a live process, -1: none
bool suser(Ret& r);
bool groupmember(uint16_t gid);

// guest memory
bool copyin(uint16_t addr, void* buf, unsigned n, Ret& r);
bool copyout(uint16_t addr, const void* buf, unsigned n, Ret& r);
int fetch_string(uint16_t addr, std::string& s, size_t max);       // errno
inline void put16(uint8_t* p, uint16_t v) { p[0] = uint8_t(v >> 8); p[1] = uint8_t(v); }
inline void put32(uint8_t* p, uint32_t v) { put16(p, uint16_t(v >> 16)); put16(p + 2, uint16_t(v)); }
inline uint16_t get16(const uint8_t* p) { return uint16_t(p[0] << 8 | p[1]); }
inline uint32_t get32(const uint8_t* p) { return uint32_t(get16(p)) << 16 | get16(p + 2); }

// bsd_sys.cpp
void init_first(bool private_run);          // before the first guest process
void syscall(unsigned n);
void print_calls();
uint32_t now_sec(uint32_t* usec);
void tick();

// bsd_sig.cpp
void post(int slot, int sig);               // psignal()
void post_pgrp(int pgrp, int sig);
int interrupted();                          // 0, or EINTR_ / ERESTART_ for a blocking call
void deliver();                             // the loop at the end of syscall() and trap()
void exec_reset();
int block_for(struct pollfd* fds, int n, long long timeout_us, int* ready);       // timeout -1: none
int wait_ready(int h, short events);        // 0, EINTR_, ERESTART_
void sys_sig(unsigned n, const Args& a, Ret& r);
void host_signal(int n);

// bsd_fs.cpp
void sys_file(unsigned n, const Args& a, Ret& r);
fs::Node namei(uint16_t addr, int how, Ret& r, std::string* out = nullptr);
void save_std_flags();
void restore_std_flags();

// bsd_proc.cpp
void sys_proc(unsigned n, const Args& a, Ret& r);
[[noreturn]] void do_exit(uint16_t status);     // exit(): status as in wait4
void exiting();                             // guest_exit(), before the status is set: every end of a process
void exited();                              // guest_exit(), after it: tell the parent

// bsd_tty.cpp
void tty_setup(int pgrp);                   // the supervisor, before the first guest process
void sys_ioctl(const Args& a, Ret& r);
int tty_check(int sig, bool always);        // job control for a background process: 0 or the error
void tty_winch();                           // the supervisor: the host window has changed

}  // namespace bsd
