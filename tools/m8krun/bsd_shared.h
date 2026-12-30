// State of the 2.11BSD interface (--abi bsd) that other processes must see: part of the shared mapping of m8krun.
// It holds what the kernel keeps in its proc and tty structures.
#pragma once
#include <atomic>
#include <cstdint>
#include <pthread.h>

constexpr int BSD_NSIG = 32, BSD_NPROC = 64, BSD_NOFILE = 30;

struct BsdProc {                            // beside ProcEnt of the same slot
    int32_t pgrp;
    std::atomic<uint32_t> mask, ignore, ctch;        // p_sigmask, p_sigignore, p_sigcatch
    uint16_t uid, ruid;
    int32_t nice;
    int32_t stopped, stopsig, waited;       // job control: stopped, by which signal, reported by wait4
    int32_t nocldstop;
    uint32_t utime, stime, nsignals;        // usage of the process and its waited children, set at exit
};
struct BsdTty {                             // struct tty of the terminal (tty.h)
    int32_t pgrp;
    uint8_t ispeed, ospeed, erase, kill;
    uint32_t flags;
    uint8_t tc[6], ltc[6];
    uint16_t winsize[4];
    int32_t line;
    int32_t changed;                        // the host terminal was set
};
struct BsdShared {
    pthread_mutex_t names;                  // held while names are resolved and used (bsd::NameLock)
    BsdProc proc[BSD_NPROC];
    BsdTty tty;
    char hostname[64];
    int32_t hostnamelen;
    int32_t hostid;
    uint32_t boottime;
};
