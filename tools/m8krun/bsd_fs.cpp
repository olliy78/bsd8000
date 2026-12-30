// 2.11BSD files: name lookup with long names and symbolic links (ufs_namei.c), directories as struct direct, struct
// stat, descriptors (kern_descrip.c, sys_generic.c) and the file system calls (ufs_syscalls.c).
//
// Confinement: a symbolic link is never followed by the host.  Its string is read and resolved like a path of the guest,
// so an absolute target starts at the root of the guest and ".." stops there.  Every host operation is made on a path
// whose directory components are real directories below a mounted one.
#include "bsd.h"

#include <algorithm>
#include <cerrno>
#include <climits>
#include <cstring>
#include <ctime>
#include <deque>
#include <dirent.h>
#include <fcntl.h>
#include <map>
#include <poll.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <unistd.h>

// ------------------------------------------------------------------------------------------------------ name lookup
namespace fs {
namespace {

std::deque<std::string> components(const std::string& s) {
    std::deque<std::string> v;
    for (size_t i = 0; i < s.size();) {
        size_t j = s.find('/', i);
        if (j == std::string::npos) j = s.size();
        if (j > i) v.push_back(s.substr(i, j - i));
        i = j + 1;
    }
    return v;
}

bool may_bsd(const Path& p, unsigned bit) {
    if (P == nullptr || P->euid == 0) return true;
    Stat st;
    if (!stat_path(p, st)) return true;
    unsigned m = bit;
    if (P->euid != st.uid) {
        m >>= 3;
        if (!bsd::groupmember(st.gid)) m >>= 3;
    }
    return (st.mode & m) != 0;
}

}  // namespace

// A directory path kept in a process (current and root directory, open directory) is made of host names.  Is every
// one of them still a directory?  One that was renamed away and replaced by a symbolic link must not be walked through.
bool intact(const Path& p) {
    for (const Elem& e : p) {
        struct stat st;
        if (e.kind == HOST && (lstat(e.host.c_str(), &st) || !S_ISDIR(st.st_mode))) return false;
    }
    return true;
}

// special_child() for the BSD calls.  A directory that only leads to a mount point (the /usr of /usr/tmp) must not hide
// the directory of the same name in the host directory above it: with -r, ROOT/usr/include stays visible beside the
// private /usr/tmp.  -> false: not a mount and not on the way to one
static bool child_of_mounts(const fs::Elem& dir, const std::vector<std::string>& at, fs::Elem& e) {
    if (!fs::special_child(at, e)) return false;
    if (e.kind == fs::VDIR && dir.kind == fs::HOST) {
        std::string hp = dir.host + "/" + at.back();
        struct stat st;
        if (lstat(hp.c_str(), &st) == 0 && S_ISDIR(st.st_mode)) {
            e.kind = fs::HOST;
            e.host = hp;
            e.dev = dir.dev;
        }
    }
    return true;
}

Node resolve_bsd(const std::string& path, const Path& cwd, const Path& root, Lookup how, bool need_access) {
    const bool nofollow = (how & NOFOLLOW) != 0 || (how & REMOVE) != 0;
    const int op = how & 3;
    Node n;
    n.path = (!path.empty() && path[0] == '/') ? root : cwd;
    if (path.size() >= bsd::MAXPATHLEN) { n.error = bsd::ENAMETOOLONG_; return n; }
    if (!intact(n.path) || !intact(root)) { n.error = V_ENOENT; return n; }
    std::deque<std::string> comps = components(path);
    n.last = ".";
    if (comps.empty()) {
        if (op != LOOKUP) n.error = path.empty() ? V_ENOENT : V_EEXIST;
        if (path.empty() && op != LOOKUP) n.error = V_ENOENT;
        n.exists = true;
        return n;
    }
    int links = 0;
    while (!comps.empty()) {
        std::string c = comps.front();
        comps.pop_front();
        const bool last = comps.empty();
        if (c.size() > bsd::NAMLEN_MAX) { n.error = bsd::ENAMETOOLONG_; return n; }
        if (!is_dir(n.path)) { n.error = V_ENOTDIR; return n; }
        if (need_access && !may_bsd(n.path, 0100)) { n.error = V_EACCES; return n; }
        if (last) n.last = c;
        if (c == ".") continue;
        if (c == "..") {                        // stops at the root of the process (chroot)
            if (n.path.size() > 1 && names_of(n.path) != names_of(root)) n.path.pop_back();
            continue;
        }
        const Elem dir = n.path.back();
        std::vector<std::string> at = names_of(n.path);
        at.push_back(c);
        Elem e;
        bool found = child_of_mounts(dir, at, e);
        if (found) {
            if (e.kind != HOST) e.dev = dir.dev;
        } else if (dir.kind == HOST) {
            std::string hp = dir.host + "/" + c;
            struct stat st;
            if (lstat(hp.c_str(), &st) == 0) {
                if (S_ISLNK(st.st_mode) && (!last || !nofollow)) {
                    char buf[bsd::MAXPATHLEN];
                    ssize_t len = readlink(hp.c_str(), buf, sizeof buf - 1);
                    if (len <= 0) { n.error = V_ENOENT; return n; }
                    if (++links > 8) { n.error = bsd::ELOOP_; return n; }
                    std::string target(buf, size_t(len));
                    std::deque<std::string> t = components(target);
                    comps.insert(comps.begin(), t.begin(), t.end());
                    if (target[0] == '/') n.path = root;
                    continue;
                }
                e.name = c;
                e.host = hp;
                e.kind = HOST;
                e.dev = dir.dev;
                found = true;
            } else if (errno != ENOENT) {
                n.error = v7errno(errno);
                return n;
            }
        }
        if (!found) {
            if (op == CREATE && last) {
                if (dir.kind != HOST) n.error = V_EROFS;
                else if (need_access && !may_bsd(n.path, 0200)) n.error = V_EACCES;
                n.name = c;
                return n;
            }
            n.error = V_ENOENT;
            return n;
        }
        if (op == REMOVE && last && need_access && !may_bsd(n.path, 0200)) { n.error = V_EACCES; return n; }
        n.path.push_back(e);
    }
    n.exists = true;
    return n;
}

}  // namespace fs

namespace bsd {
namespace {

enum { IFMT_ = 0170000, IFDIR_ = 0040000, IFCHR_ = 0020000, IFREG_ = 0100000, IFLNK_ = 0120000 };
enum { O_NONBLOCK_ = 4, O_APPEND_ = 8, O_SHLOCK_ = 0x10, O_EXLOCK_ = 0x20, O_CREAT_ = 0x200, O_TRUNC_ = 0x400,
       O_EXCL_ = 0x800, O_NOCTTY_ = 0x4000 };
enum { UF_IMMUTABLE_ = 2, UF_APPEND_ = 4, UF_SETTABLE_ = 0xFF, SF_IMMUTABLE_ = 0x200, SF_APPEND_ = 0x400 };
constexpr unsigned IMMUTABLE_ = UF_IMMUTABLE_ | SF_IMMUTABLE_, APPEND_ = UF_APPEND_ | SF_APPEND_;
constexpr unsigned DIRBLKSIZ = 512, DIRENTS_MAX = 0xFFFF;
int std_flags[3] = {-1, -1, -1};

// ------------------------------------------------------------------------------------------------------------ stat
struct Stat211 {
    uint16_t dev = 0, ino = 0, mode = 0, nlink = 1, uid = 0, gid = 1, rdev = 0, flags = 0;
    uint32_t size = 0, atime = 0, mtime = 0, ctime = 0;
};

std::string dir211(const fs::Path& p);

void from_host(const struct stat& h, Stat211& st, int gdev) {
    InoEnt* e = fs::ino_ent(uint64_t(h.st_dev), uint64_t(h.st_ino));
    unsigned type = S_ISDIR(h.st_mode) ? IFDIR_ : S_ISLNK(h.st_mode) ? IFLNK_ : S_ISCHR(h.st_mode) ? IFCHR_ : IFREG_;
    st.dev = uint16_t(gdev);
    st.ino = uint16_t(e - shm->ino);
    st.mode = uint16_t(type | (e->has_mode ? e->mode : h.st_mode & 0777));
    st.uid = e->uid;
    st.gid = e->gid;
    st.flags = e->flags;
    st.nlink = uint16_t(h.st_nlink);
    st.size = uint32_t(h.st_size);
    st.atime = uint32_t(h.st_atime);
    st.mtime = uint32_t(h.st_mtime);
    st.ctime = uint32_t(h.st_ctime);
}

bool node_stat(const fs::Path& p, Stat211& st) {
    const fs::Elem& e = p.back();
    st = Stat211();
    if (e.kind != fs::HOST) {
        fs::Stat v;
        if (!fs::stat_path(p, v)) return false;
        st.ino = v.ino;
        st.mode = v.mode;
        st.nlink = v.nlink;
        st.dev = uint16_t(e.dev);
        st.rdev = e.kind == fs::DEV ? (e.name == "console" ? 0 : e.name == "tty" ? 0x100 : 0x202) : 0;
        if (e.kind == fs::VDIR) st.size = uint32_t(dir211(p).size());
        return true;
    }
    struct stat h;
    if (lstat(e.host.c_str(), &h)) return false;
    from_host(h, st, e.dev);
    if (p.size() == 1) st.ino = 2;
    if (S_ISDIR(h.st_mode)) st.size = uint32_t(dir211(p).size());
    return true;
}

bool fd_stat(const Fd& f, Stat211& st) {
    if (f.kind == FD_DIR) return fs::intact(f.path) && node_stat(f.path, st);
    struct stat h;
    if (fstat(f.h, &h)) return false;
    st = Stat211();
    switch (f.kind) {
    case FD_TTY: case FD_CHAR:
        st.ino = 3;
        st.mode = IFCHR_ | 0622;
        break;
    case FD_NULL:
        st.ino = 5;
        st.mode = IFCHR_ | 0666;
        st.rdev = 0x202;
        break;
    case FD_PIPE: {
        from_host(h, st, 0x100);
        st.mode = IFREG_;
        st.nlink = 0;
        int n = 0;
        ioctl(f.h, FIONREAD, &n);
        st.size = uint32_t(n);
        break;
    }
    default:
        from_host(h, st, f.path.empty() ? 0x101 : f.path.back().dev);
    }
    return true;
}

void put_stat(const Stat211& s, uint16_t addr, Ret& r) {
    uint8_t b[52] = {};
    put16(b, s.dev);
    put16(b + 2, s.ino);
    put16(b + 4, s.mode);
    put16(b + 6, s.nlink);
    put16(b + 8, s.uid);
    put16(b + 10, s.gid);
    put16(b + 12, s.rdev);
    put32(b + 14, s.size);
    put32(b + 18, s.atime);
    put32(b + 24, s.mtime);
    put32(b + 30, s.ctime);
    put32(b + 36, 1024);                                    // st_blksize
    put32(b + 40, (s.size + 1023) >> 10);                   // st_blocks
    put16(b + 44, s.flags);
    copyout(addr, b, sizeof b, r);
}

// ------------------------------------------------------------------------------------------------------ directories
std::string dir211(const fs::Path& p) {
    std::vector<std::pair<std::string, uint16_t>> entries;
    auto ino_of_path = [](const fs::Path& q) {
        fs::Stat st;
        if (q.back().kind == fs::HOST) {
            struct stat h;
            if (q.size() == 1) return uint16_t(2);
            return lstat(q.back().host.c_str(), &h) ? uint16_t(0) : fs::ino_of(uint64_t(h.st_dev), uint64_t(h.st_ino));
        }
        return fs::stat_path(q, st) ? st.ino : uint16_t(0);
    };
    fs::Path parent = p;
    if (parent.size() > 1) parent.pop_back();
    entries.emplace_back(".", ino_of_path(p));
    entries.emplace_back("..", ino_of_path(parent));
    std::map<std::string, uint16_t> names;
    const fs::Elem& e = p.back();
    if (e.kind == fs::HOST) {
        if (DIR* d = opendir(e.host.c_str())) {
            while (struct dirent* de = readdir(d)) {
                std::string name = de->d_name;
                if (name == "." || name == ".." || name.size() > NAMLEN_MAX || names.size() >= DIRENTS_MAX) continue;
                struct stat h;
                if (lstat((e.host + "/" + name).c_str(), &h) == 0)
                    names[name] = fs::ino_of(uint64_t(h.st_dev), uint64_t(h.st_ino));
            }
            closedir(d);
        }
    }
    std::vector<std::string> at = fs::names_of(p);
    for (auto& x : fs::extra_names(at)) {
        std::vector<std::string> child = at;
        child.push_back(x);
        fs::Elem c;
        if (!child_of_mounts(e, child, c)) continue;
        if (c.kind != fs::HOST) c.dev = e.dev;
        fs::Path q = p;
        q.push_back(c);
        if (c.kind == fs::HOST) {
            struct stat h;
            if (lstat(c.host.c_str(), &h) == 0) names[x] = fs::ino_of(uint64_t(h.st_dev), uint64_t(h.st_ino));
        } else {
            names[x] = ino_of_path(q);
        }
    }
    for (auto& kv : names) entries.emplace_back(kv.first, kv.second);

    std::string out;
    size_t last = 0;                        // start of the entry before
    auto fill_block = [&]() {
        size_t pad = (DIRBLKSIZ - out.size() % DIRBLKSIZ) % DIRBLKSIZ;
        if (!pad) return;
        size_t reclen = out.size() + pad - last;
        out[last + 2] = char(reclen >> 8);
        out[last + 3] = char(reclen & 0xFF);
        out.append(pad, '\0');
    };
    for (auto& kv : entries) {
        size_t len = (6 + kv.first.size() + 1 + 3) & ~size_t(3);
        if (out.size() % DIRBLKSIZ && out.size() % DIRBLKSIZ + len > DIRBLKSIZ) fill_block();
        last = out.size();
        uint8_t h[6];
        put16(h, kv.second);
        put16(h + 2, uint16_t(len));
        put16(h + 4, uint16_t(kv.first.size()));
        out.append(reinterpret_cast<char*>(h), 6);
        out += kv.first;
        out.append(len - 6 - kv.first.size(), '\0');
    }
    fill_block();
    return out;
}

int move_high(int h) {
    if (h < 0) return h;
    int x = fcntl(h, F_DUPFD_CLOEXEC, 100);
    close(h);
    return x;
}

int dir_fd(const fs::Path& p) {
    int h = move_high(memfd_create("dir", 0));
    std::string d = dir211(p);
    if (h >= 0 && pwrite(h, d.data(), d.size(), 0) != ssize_t(d.size())) {
        close(h);
        return -1;
    }
    return h;
}

void dir_refresh(Fd& f) {                   // read from its start: take the current contents
    if (lseek(f.h, 0, SEEK_CUR) != 0 || !fs::intact(f.path)) return;
    std::string d = dir211(f.path);
    if (ftruncate(f.h, 0) == 0 && pwrite(f.h, d.data(), d.size(), 0) != ssize_t(d.size())) return;
}

// ------------------------------------------------------------------------------------------------------ descriptors
Fd* getf(int n, Ret& r) {
    if (n >= 0 && n < BSD_NOFILE && P->fd[n].h >= 0) return &P->fd[n];
    r.err = EBADF_;
    return nullptr;
}

int ufalloc(int from, Ret& r) {
    for (int i = from; i < BSD_NOFILE; i++)
        if (P->fd[i].h < 0) return i;
    r.err = EMFILE_;
    return -1;
}

bool nonblocking(const Fd& f) {
    int fl = fcntl(f.h, F_GETFL);
    return fl >= 0 && (fl & O_NONBLOCK);
}

void dupit(int to, const Fd& f, Ret& r) {
    Fd copy = f;
    copy.h = fcntl(f.h, F_DUPFD_CLOEXEC, 100);
    copy.cloexec = false;
    if (copy.h < 0) {
        r.err = EMFILE_;
        return;
    }
    if (P->fd[to].h >= 0) close(P->fd[to].h);
    P->fd[to] = copy;
    r.one(uint16_t(to));
}

bool text_busy(const struct stat& st) {
    for (auto& e : shm->proc)
        if (e.used && !e.xstat_set && e.text_ino == uint64_t(st.st_ino) && e.text_dev == uint64_t(st.st_dev)) return true;
    return false;
}

// ----------------------------------------------------------------------------------------------------------- inodes
bool allowed(const Stat211& st, unsigned bit) {
    if (P->euid == 0) return true;
    unsigned m = bit;
    if (P->euid != st.uid) {
        m >>= 3;
        if (!groupmember(st.gid)) m >>= 3;
    }
    return (st.mode & m) != 0;
}

InoEnt* inode_of(const std::string& host) {
    struct stat st;
    if (lstat(host.c_str(), &st)) return nullptr;
    return fs::ino_ent(uint64_t(st.st_dev), uint64_t(st.st_ino));
}

// the guest mode of a host object; bits the host file must not get (set-id) or must keep (owner rw) live in the table
void set_mode(const std::string& host, unsigned mode) {
    mode &= 07777;
    struct stat st;
    if (lstat(host.c_str(), &st)) return;
    InoEnt* e = fs::ino_ent(uint64_t(st.st_dev), uint64_t(st.st_ino));
    if (!S_ISLNK(st.st_mode)) {
        unsigned keep = S_ISDIR(st.st_mode) ? 0700 : 0600;
        if (chmod(host.c_str(), (mode & 0777) | keep)) return;
    }
    e->mode = uint16_t(mode);
    e->has_mode = 1;
}

// maknode(): the owner is the caller, the group that of the directory
void new_inode(const fs::Node& n, const std::string& host, unsigned mode) {
    InoEnt* e = inode_of(host);
    if (!e) return;
    Stat211 dir;
    node_stat(n.path, dir);
    e->uid = P->euid;
    e->gid = dir.gid;
    e->flags = 0;
    e->has_mode = 0;
    set_mode(host, mode & ~P->cmask);
}

fs::Path child_path(const fs::Node& n, const std::string& host) {
    fs::Path p = n.path;
    fs::Elem e = n.elem();
    e.name = n.name;
    e.host = host;
    p.push_back(e);
    return p;
}

// namei with DELETE: the sticky bit of the directory, immutable and append-only files
bool may_remove(const fs::Path& p, Ret& r) {
    Stat211 st, dir;
    fs::Path parent = p;
    if (parent.size() > 1) parent.pop_back();
    if (!node_stat(p, st) || !node_stat(parent, dir)) return r.fail(ENOENT_);
    if ((st.flags & (IMMUTABLE_ | APPEND_)) || (dir.flags & APPEND_)) return r.fail(EPERM_);
    if ((dir.mode & 01000) && P->euid && P->euid != dir.uid && P->euid != st.uid) return r.fail(EPERM_);
    return true;
}

// ------------------------------------------------------------------------------------------------------------- open
void do_open(uint16_t namep, unsigned mode, unsigned crtmode, Ret& r) {
    const unsigned acc = ((mode & 3) + 1) & 3;          // FFLAGS(): 3 gives neither
    const bool creat = mode & O_CREAT_, trunc = mode & O_TRUNC_;
    int fd = ufalloc(0, r);
    if (fd < 0) return;
    std::string name;
    fs::Node n = namei(namep, creat ? fs::CREATE : fs::LOOKUP, r, &name);
    if (r.err) return;
    if (creat && (mode & O_EXCL_)) {                    // a symbolic link exists, wherever it points
        fs::Node l = fs::resolve(name, P->cwd, P->root, fs::Lookup(fs::LOOKUP | fs::NOFOLLOW));
        if (l.exists && !l.error) {
            r.err = EEXIST_;
            return;
        }
    }
    Fd f;
    f.acc = uint8_t(acc);
    int flags = acc == 1 ? O_RDONLY : acc == 2 ? O_WRONLY : O_RDWR;
    if (mode & O_APPEND_) flags |= O_APPEND;
    if (mode & O_NONBLOCK_) flags |= O_NONBLOCK;
    int h = -1;
    if (!n.exists) {
        std::string host = n.host_new();
        h = open(host.c_str(), flags | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
        if (h < 0) {
            r.err = v7errno(errno);
            return;
        }
        new_inode(n, host, crtmode & 06777);
        f.kind = FD_FILE;
        f.path = child_path(n, host);
    } else {
        const fs::Elem& e = n.elem();
        f.path = n.path;
        if (e.kind == fs::DEV) {
            if (e.name == "null") {
                h = open("/dev/null", flags);
                f.kind = FD_NULL;
            } else {
                if (e.name == "tty" && L.noctty) {
                    r.err = ENXIO_;
                    return;
                }
                h = open("/dev/tty", flags | O_NOCTTY);
                f.kind = FD_TTY;
                if (h < 0 && e.name == "console") {
                    h = dup(2);
                    f.kind = isatty(h) ? FD_TTY : FD_CHAR;
                }
                if (h < 0) errno = ENXIO;
                else if (!(mode & O_NOCTTY_) && me().pgrp == 0) {     // ttyopen(): take the terminal
                    L.noctty = false;
                    if (!sh().tty.pgrp) sh().tty.pgrp = P->me().pid;
                    me().pgrp = sh().tty.pgrp;
                }
            }
        } else {
            Stat211 st;
            if (!node_stat(n.path, st)) {
                r.err = ENOENT_;
                return;
            }
            bool isdir = (st.mode & IFMT_) == IFDIR_;
            if (isdir && ((acc & 2) || trunc)) {
                r.err = EISDIR_;
                return;
            }
            if (((acc & 1) && !allowed(st, 0400)) || (((acc & 2) || trunc) && !allowed(st, 0200))) {
                r.err = EACCES_;
                return;
            }
            if (((acc & 2) || trunc) && ((st.flags & IMMUTABLE_) || ((st.flags & APPEND_) && (trunc || !(mode & O_APPEND_))))) {
                r.err = EPERM_;
                return;
            }
            if (isdir) {
                h = dir_fd(n.path);
                f.kind = FD_DIR;
            } else {
                struct stat hs;
                if (lstat(e.host.c_str(), &hs)) {
                    r.err = v7errno(errno);
                    return;
                }
                if (!S_ISREG(hs.st_mode)) {             // devices and FIFOs of the host stay closed
                    r.err = ENXIO_;
                    return;
                }
                if (((acc & 2) || trunc) && text_busy(hs)) {
                    r.err = ETXTBSY_;
                    return;
                }
                h = open(e.host.c_str(), flags | O_NOFOLLOW | (trunc ? O_TRUNC : 0));
                f.kind = FD_FILE;
            }
        }
    }
    if (h < 0) {
        r.err = v7errno(errno);
        return;
    }
    f.h = h >= 100 ? h : move_high(h);
    if (mode & (O_SHLOCK_ | O_EXLOCK_)) {
        if (flock(f.h, (mode & O_EXLOCK_ ? LOCK_EX : LOCK_SH) | LOCK_NB)) {
            close(f.h);
            r.err = EWOULDBLOCK_;
            return;
        }
    }
    P->fd[fd] = f;
    r.one(uint16_t(fd));
}

// ------------------------------------------------------------------------------------------------------- read, write
struct Vec {
    uint16_t base, len;
};

bool fetch_iov(uint16_t iovp, unsigned cnt, std::vector<Vec>& v, Ret& r) {
    if (cnt > 16) return r.fail(EINVAL_);
    uint8_t b[64];
    if (!copyin(iovp, b, 4 * cnt, r)) return false;
    for (unsigned i = 0; i < cnt; i++) v.push_back({get16(b + 4 * i), get16(b + 4 * i + 2)});
    return true;
}

void do_read(int fd, const std::vector<Vec>& v, Ret& r) {
    Fd* f = getf(fd, r);
    if (!f) return;
    if (!(f->acc & 1)) {
        r.err = EBADF_;
        return;
    }
    size_t count = 0;
    for (auto& x : v) count += x.len;
    if (count > 0xFFFF) {
        r.err = EINVAL_;
        return;
    }
    if (f->kind == FD_DIR) {
        NameLock lock;
        dir_refresh(*f);
    }
    if (f->kind == FD_TTY && (r.err = tty_check(TTIN, true))) return;
    static uint8_t tmp[65536];
    ssize_t n;
    for (;;) {
        bool nb = nonblocking(*f);
        if (!nb && (f->kind == FD_PIPE || f->kind == FD_TTY || f->kind == FD_CHAR))
            if ((r.err = wait_ready(f->h, POLLIN))) return;
        n = read(f->h, tmp, count);
        if (n >= 0) break;
        if (errno == EAGAIN && nb) {
            r.err = EWOULDBLOCK_;
            return;
        }
        if (errno != EINTR && errno != EAGAIN) {
            r.err = v7errno(errno);
            return;
        }
        if ((r.err = interrupted())) return;
    }
    size_t done = 0;
    for (auto& x : v) {
        unsigned part = unsigned(std::min<size_t>(x.len, size_t(n) - done));
        if (part && !copyout(x.base, tmp + done, part, r)) return;
        done += part;
    }
    r.one(uint16_t(n));
}

// one write without sleeping in the host, so that a signal cannot be lost on the way into it
ssize_t write_nowait(int h, const uint8_t* p, size_t n) {
    struct iovec io = {const_cast<uint8_t*>(p), n};
    ssize_t w = pwritev2(h, &io, 1, -1, RWF_NOWAIT);
    if (w < 0 && errno == EOPNOTSUPP) w = write(h, p, n);
    return w;
}

void do_write(int fd, const std::vector<Vec>& v, Ret& r) {
    Fd* f = getf(fd, r);
    if (!f) return;
    if (!(f->acc & 2)) {
        r.err = EBADF_;
        return;
    }
    static uint8_t tmp[65536];
    size_t count = 0;
    for (auto& x : v) {
        if (count + x.len > 0xFFFF) {
            r.err = EINVAL_;
            return;
        }
        if (x.len && !copyin(x.base, tmp + count, x.len, r)) return;
        count += x.len;
    }
    if (f->kind == FD_TTY && (sh().tty.flags & 0x00400000) && (r.err = tty_check(TTOU, false))) return;    // TOSTOP
    size_t done = 0;
    while (done < count) {
        size_t chunk = count - done;
        ssize_t n = f->kind == FD_PIPE ? write_nowait(f->h, tmp + done, std::min<size_t>(chunk, 4096))
                                       : write(f->h, tmp + done, chunk);
        if (n >= 0) {
            done += size_t(n);
            continue;
        }
        int err = 0;
        if (errno == EAGAIN && nonblocking(*f)) err = EWOULDBLOCK_;
        else if (errno == EAGAIN) err = wait_ready(f->h, POLLOUT);
        else if (errno == EINTR) err = interrupted();
        else {
            if (errno == EPIPE) post(P->slot, PIPE);
            err = v7errno(errno);
        }
        if (err) {
            if (done && err != EPIPE_) break;       // part of it is written: that is the result
            r.err = err;
            return;
        }
    }
    r.one(uint16_t(done));
}

// ----------------------------------------------------------------------------------------------------------- select
void do_select(const Args& a, bool is_pselect, Ret& r) {
    int nd = a.i(0);
    if (nd > BSD_NOFILE) nd = BSD_NOFILE;
    if (nd < 0) {
        r.err = EINVAL_;
        return;
    }
    const unsigned bytes = nd ? 4 : 0;                      // one fd_mask (long) per set
    uint32_t in[3] = {}, out[3] = {};
    for (int s = 0; s < 3; s++) {
        uint8_t b[4] = {};
        if (a[1 + s] && !copyin(a[1 + s], b, bytes, r)) return;
        in[s] = get32(b);
    }
    bool set_mask = false;
    uint32_t mask = 0;
    if (is_pselect && a[5]) {
        uint8_t b[4];
        if (!copyin(a[5], b, 4, r)) return;
        mask = get32(b) & ~(sigbit(KILL) | sigbit(STOP));
        set_mask = true;
    }
    long long timeout = -1;
    if (a[4]) {
        uint8_t b[8];
        if (!copyin(a[4], b, 8, r)) return;
        int32_t sec = int32_t(get32(b)), frac = int32_t(get32(b + 4));
        if (sec < 0 || frac < 0 || frac >= (is_pselect ? 1000000000 : 1000000) || sec > 100000000) {
            r.err = EINVAL_;
            return;
        }
        timeout = sec * 1000000ll + (is_pselect ? (frac + 999) / 1000 : frac);
    }
    std::vector<struct pollfd> fds;
    std::vector<int> num;
    for (int i = 0; i < nd; i++) {
        bool rd = in[0] >> i & 1, wr = in[1] >> i & 1, ex = in[2] >> i & 1;
        if (!rd && !wr && !ex) continue;
        Fd* f = getf(i, r);
        if (!f) return;
        fds.push_back({f->h, short((rd ? POLLIN : 0) | (wr ? POLLOUT : 0)), 0});
        num.push_back(i);
    }
    if (set_mask) {
        L.oldmask = me().mask;
        L.use_oldmask = true;
        me().mask = mask;
    }
    int ready = 0;
    int err = block_for(fds.data(), int(fds.size()), timeout, &ready);
    if (err) {                                              // select is never restarted
        r.err = EINTR_;
        return;
    }
    if (set_mask) {
        me().mask = L.oldmask;
        L.use_oldmask = false;
    }
    int count = 0;
    for (size_t k = 0; k < fds.size(); k++) {
        int i = num[k];
        short got = fds[k].revents;
        if ((in[0] >> i & 1) && (got & (POLLIN | POLLHUP | POLLERR))) out[0] |= 1u << i, count++;
        if ((in[1] >> i & 1) && (got & (POLLOUT | POLLERR))) out[1] |= 1u << i, count++;
    }
    for (int s = 0; s < 3; s++) {
        uint8_t b[4];
        put32(b, out[s]);
        if (a[1 + s] && !copyout(a[1 + s], b, bytes, r)) return;
    }
    r.one(uint16_t(count));
}

// ------------------------------------------------------------------------------------------------------ name calls
bool host_object(const fs::Node& n, Ret& r) { return n.elem().kind == fs::HOST || r.fail(EROFS_); }

// chown(), chmod(), ...: the object of a name, with its attributes
bool named(uint16_t namep, int how, fs::Node& n, Stat211& st, Ret& r) {
    n = namei(namep, how, r);
    if (r.err) return false;
    return node_stat(n.path, st) || r.fail(ENOENT_);
}

// fchmod(), ...: the object of a descriptor of a file or a directory
bool of_fd(int fd, std::string& host, Stat211& st, Ret& r) {
    Fd* f = getf(fd, r);
    if (!f) return false;
    if (f->kind != FD_FILE && f->kind != FD_DIR) return r.fail(EINVAL_);
    if (f->path.empty() || f->path.back().kind != fs::HOST) return r.fail(EROFS_);
    host = f->path.back().host;
    struct stat h;                          // the file may have been renamed or removed since it was opened
    if (f->kind == FD_FILE) {
        if (fstat(f->h, &h)) return r.fail(EBADF_);
        host = "/proc/self/fd/" + std::to_string(f->h);
        from_host(h, st, f->path.back().dev);
    } else if (!fs::intact(f->path) || !node_stat(f->path, st)) {
        return r.fail(ENOENT_);
    }
    return true;
}

void change_mode(const std::string& host, const Stat211& st, unsigned mode, Ret& r) {
    mode &= 07777;
    if (P->euid != st.uid && !suser(r)) return;
    if (P->euid) {
        if ((st.mode & IFMT_) != IFDIR_ && (mode & 01000)) {
            r.err = EFTYPE_;
            return;
        }
        if (!groupmember(st.gid) && (mode & 02000)) {
            r.err = EPERM_;
            return;
        }
    }
    if (st.flags & (IMMUTABLE_ | APPEND_)) {
        r.err = EPERM_;
        return;
    }
    struct stat h;
    if (stat(host.c_str(), &h)) {
        r.err = v7errno(errno);
        return;
    }
    InoEnt* e = fs::ino_ent(uint64_t(h.st_dev), uint64_t(h.st_ino));
    if (chmod(host.c_str(), (mode & 0777) | (S_ISDIR(h.st_mode) ? 0700 : 0600))) {
        r.err = v7errno(errno);
        return;
    }
    e->mode = uint16_t(mode);
    e->has_mode = 1;
}

// the record of the owner of an object, which the host never gets
InoEnt* record(const std::string& host, bool follow) {
    struct stat h;
    if (follow ? stat(host.c_str(), &h) : lstat(host.c_str(), &h)) return nullptr;
    return fs::ino_ent(uint64_t(h.st_dev), uint64_t(h.st_ino));
}

void change_owner(InoEnt* e, const Stat211& st, uint16_t uid, uint16_t gid, Ret& r) {
    if (!e) {
        r.err = ENOENT_;
        return;
    }
    if (uid == 0xFFFF) uid = st.uid;
    if (gid == 0xFFFF) gid = st.gid;
    if ((P->euid != st.uid || uid != st.uid || !groupmember(gid)) && !suser(r)) return;
    if (st.flags & (IMMUTABLE_ | APPEND_)) {
        r.err = EPERM_;
        return;
    }
    unsigned mode = st.mode & 07777;
    if (uid != st.uid && P->euid) mode &= ~04000u;
    if (gid != st.gid && P->euid) mode &= ~02000u;
    if (mode != (st.mode & 07777u)) {
        e->mode = uint16_t(mode);
        e->has_mode = 1;
    }
    e->uid = uid;
    e->gid = gid;
}

void change_flags(InoEnt* e, const Stat211& st, uint16_t flags, Ret& r) {
    if (!e) {
        r.err = ENOENT_;
        return;
    }
    if (P->euid != st.uid && !suser(r)) return;
    if (P->euid) {
        if ((st.flags & (SF_IMMUTABLE_ | SF_APPEND_)) || (flags & ~UF_SETTABLE_ & ~st.flags)) {
            r.err = EPERM_;
            return;
        }
        flags = uint16_t((st.flags & ~UF_SETTABLE_) | (flags & UF_SETTABLE_));
    }
    e->flags = flags;
}

void do_truncate(const std::string& host, int h, const Stat211& st, int32_t length, Ret& r) {
    if (st.flags & (IMMUTABLE_ | APPEND_)) {
        r.err = EPERM_;
        return;
    }
    if (length < 0) {
        r.err = EINVAL_;
        return;
    }
    if (h >= 0 ? ftruncate(h, length) : truncate(host.c_str(), length)) r.err = v7errno(errno);
}

void do_link(const Args& a, Ret& r) {
    fs::Node src = namei(a[0], fs::LOOKUP, r);
    if (r.err) return;
    Stat211 st;
    node_stat(src.path, st);
    if ((st.mode & IFMT_) == IFDIR_) {          // the host has no hard links of directories
        r.err = EPERM_;
        return;
    }
    if (st.flags & (IMMUTABLE_ | APPEND_)) {
        r.err = EPERM_;
        return;
    }
    fs::Node dst = namei(a[1], fs::CREATE | fs::NOFOLLOW, r);
    if (r.err) return;
    if (dst.exists) r.err = EEXIST_;
    else if (src.elem().kind != fs::HOST || src.elem().dev != dst.elem().dev) r.err = EXDEV_;
    else if (link(src.elem().host.c_str(), dst.host_new().c_str())) r.err = v7errno(errno);
}

void do_unlink(uint16_t namep, Ret& r) {
    fs::Node n = namei(namep, fs::REMOVE, r);
    if (r.err) return;
    Stat211 st;
    if (!node_stat(n.path, st)) {
        r.err = ENOENT_;
        return;
    }
    if ((st.mode & IFMT_) == IFDIR_) {          // rmdir: the host cannot unlink a directory
        r.err = EPERM_;
        return;
    }
    if (!host_object(n, r)) return;
    if (fs::is_mount_point(n.path)) r.err = EBUSY_;
    else if (may_remove(n.path, r) && unlink(n.elem().host.c_str())) r.err = v7errno(errno);
}

void do_rmdir(uint16_t namep, Ret& r) {
    fs::Node n = namei(namep, fs::REMOVE, r);
    if (r.err) return;
    Stat211 st;
    if (!node_stat(n.path, st)) r.err = ENOENT_;
    else if (n.last == ".") r.err = EINVAL_;
    else if (n.last == "..") r.err = ENOTEMPTY_;
    else if ((st.mode & IFMT_) != IFDIR_) r.err = ENOTDIR_;
    else if (fs::is_mount_point(n.path) || n.elem().kind != fs::HOST) r.err = EBUSY_;
    else if (may_remove(n.path, r) && rmdir(n.elem().host.c_str()))
        r.err = errno == ENOTEMPTY || errno == EEXIST ? ENOTEMPTY_ : v7errno(errno);
}

bool empty_dir(const std::string& host) {
    DIR* d = opendir(host.c_str());
    if (!d) return true;
    bool empty = true;
    while (struct dirent* de = readdir(d))
        if (strcmp(de->d_name, ".") && strcmp(de->d_name, "..")) empty = false;
    closedir(d);
    return empty;
}

void do_rename(const Args& a, Ret& r) {
    fs::Node from = namei(a[0], fs::REMOVE, r);
    if (r.err) return;
    Stat211 st;
    if (!node_stat(from.path, st)) {
        r.err = ENOENT_;
        return;
    }
    const bool isdir = (st.mode & IFMT_) == IFDIR_;
    if (isdir && (from.last == "." || from.last == "..")) {
        r.err = EINVAL_;
        return;
    }
    fs::Node to = namei(a[1], fs::CREATE | fs::NOFOLLOW, r);
    if (r.err) return;
    if (!host_object(from, r)) return;
    if (fs::is_mount_point(from.path) || (to.exists && fs::is_mount_point(to.path))) {
        r.err = EBUSY_;
        return;
    }
    // the directory that gets the new name
    fs::Path dir = to.path;
    if (to.exists) dir.pop_back();
    if (dir.back().kind != fs::HOST) {
        r.err = EROFS_;
        return;
    }
    if (dir.back().dev != from.elem().dev) {    // across mounted directories: never a rename of the host
        r.err = EXDEV_;
        return;
    }
    Stat211 dst;
    node_stat(dir, dst);
    if (P->euid && !allowed(dst, 0200)) {
        r.err = EACCES_;
        return;
    }
    if (!may_remove(from.path, r)) return;
    std::string host = to.exists ? to.elem().host : to.host_new();
    if (to.exists) {
        Stat211 old;
        node_stat(to.path, old);
        const bool olddir = (old.mode & IFMT_) == IFDIR_;
        if (!may_remove(to.path, r)) return;
        if (olddir && old.size && !empty_dir(to.elem().host)) {      // before the types are compared, as PL500 does
            r.err = ENOTEMPTY_;
            return;
        }
        if (olddir && !isdir) {
            r.err = ENOTDIR_;
            return;
        }
        if (!olddir && isdir) {
            r.err = EISDIR_;
            return;
        }
    }
    if (rename(from.elem().host.c_str(), host.c_str()))
        r.err = errno == ENOTEMPTY || errno == EEXIST ? ENOTEMPTY_ : v7errno(errno);
}

void do_symlink(const Args& a, Ret& r) {
    std::string target;
    if ((r.err = fetch_string(a[0], target, MAXPATHLEN - 1))) return;
    fs::Node n = namei(a[1], fs::CREATE | fs::NOFOLLOW, r);
    if (r.err) return;
    if (n.exists) {
        r.err = EEXIST_;
        return;
    }
    std::string host = n.host_new();
    if (symlink(target.c_str(), host.c_str())) r.err = v7errno(errno);
    else new_inode(n, host, 0777);
}

void do_readlink(const Args& a, Ret& r) {
    fs::Node n = namei(a[0], fs::LOOKUP | fs::NOFOLLOW, r);
    if (r.err) return;
    Stat211 st;
    if (!node_stat(n.path, st) || (st.mode & IFMT_) != IFLNK_) {
        r.err = EINVAL_;
        return;
    }
    char buf[MAXPATHLEN];
    ssize_t len = readlink(n.elem().host.c_str(), buf, sizeof buf);
    if (len < 0) {
        r.err = v7errno(errno);
        return;
    }
    unsigned count = std::min<unsigned>(a[2], unsigned(len));
    if (copyout(a[1], buf, count, r)) r.one(uint16_t(count));
}

void do_utimes(const Args& a, Ret& r) {
    struct timespec ts[2] = {};
    ts[0].tv_nsec = ts[1].tv_nsec = UTIME_NOW;
    if (opt.have_time) ts[0] = ts[1] = {opt.fixed_time, 0};
    if (a[1]) {
        uint8_t b[16];
        if (!copyin(a[1], b, 16, r)) return;
        for (int i = 0; i < 2; i++) ts[i] = {int32_t(get32(b + 8 * i)), long(get32(b + 8 * i + 4)) * 1000};
    }
    fs::Node n;
    Stat211 st;
    if (!named(a[0], fs::LOOKUP, n, st, r) || !host_object(n, r)) return;
    if (P->euid != st.uid && !(a[1] == 0 && allowed(st, 0200)) && !suser(r)) return;
    if (utimensat(AT_FDCWD, n.elem().host.c_str(), ts, AT_SYMLINK_NOFOLLOW)) r.err = v7errno(errno);
}

// ------------------------------------------------------------------------------------------------- file systems
// struct statfs: the same numbers on every host
void fill_statfs(uint8_t b[232], const std::string& on, uint16_t fsid) {
    memset(b, 0, 232);
    put16(b, 1);                            // MOUNT_UFS
    put16(b + 4, 1024);
    put16(b + 6, 1024);
    put32(b + 8, 8000);                     // blocks, free, available
    put32(b + 12, 4000);
    put32(b + 16, 4000);
    put16(b + 20, 1024);                    // files, free
    put16(b + 22, 512);
    put32(b + 24, fsid);
    memcpy(b + 52, on.c_str(), std::min<size_t>(on.size(), 89));
    memcpy(b + 142, "m8krun", 6);
}

std::string mount_name(fs::Path p) {
    while (p.size() > 1 && !fs::is_mount_point(p)) p.pop_back();
    std::string s;
    for (size_t i = 1; i < p.size(); i++) s += "/" + p[i].name;
    return s.empty() ? "/" : s;
}

void do_statfs(const fs::Path& p, uint16_t addr, Ret& r) {
    uint8_t b[232];
    fill_statfs(b, mount_name(p), uint16_t(p.back().dev));
    copyout(addr, b, sizeof b, r);
}

}  // namespace

fs::Node namei(uint16_t addr, int how, Ret& r, std::string* out) {
    std::string s;
    fs::Node n;
    if ((r.err = fetch_string(addr, s, MAXPATHLEN - 1))) return n;
    if (out) *out = s;
    n = fs::resolve(s, P->cwd, P->root, fs::Lookup(how));
    r.err = n.error;
    return n;
}

void save_std_flags() {
    for (int i = 0; i < 3; i++) std_flags[i] = fcntl(i, F_GETFL);
}

// the guest may have set O_NONBLOCK or O_APPEND on descriptors it shares with the caller of m8krun
void restore_std_flags() {
    for (int i = 0; i < 3; i++)
        if (std_flags[i] >= 0) fcntl(i, F_SETFL, std_flags[i]);
}

void sys_file(unsigned n, const Args& a, Ret& r) {
    // the calls that may sleep take the lock only where they use a name; lseek of a directory takes it itself
    NameLock lock;
    switch (n) {
    case 3: case 4: case 19: case 65: case 93: case 120: case 121: case 131: lock.release(); break;
    }
    switch (n) {
    case 3: do_read(a.i(0), {{a[1], a[2]}}, r); break;
    case 4: do_write(a.i(0), {{a[1], a[2]}}, r); break;
    case 5: do_open(a[0], a[1], a[2], r); break;
    case 6:
        if (Fd* f = getf(a.i(0), r)) {
            close(f->h);
            *f = Fd();
        }
        break;
    case 9: do_link(a, r); break;
    case 10: do_unlink(a[0], r); break;
    case 12: case 61: {                     // chdir, chroot
        if (n == 61 && !suser(r)) break;
        fs::Node x;
        Stat211 st;
        if (!named(a[0], fs::LOOKUP, x, st, r)) break;
        if ((st.mode & IFMT_) != IFDIR_) r.err = ENOTDIR_;
        else if (!allowed(st, 0100)) r.err = EACCES_;
        else (n == 12 ? P->cwd : P->root) = x.path;
        break;
    }
    case 13: {                              // fchdir
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        Stat211 st;
        if (f->kind != FD_DIR) r.err = f->kind == FD_PIPE ? EINVAL_ : ENOTDIR_;
        else if (!fs::intact(f->path)) r.err = ENOENT_;
        else if (!node_stat(f->path, st) || !allowed(st, 0100)) r.err = EACCES_;
        else P->cwd = f->path;
        break;
    }
    case 14: {                              // mknod: no device nodes on the host
        if (!suser(r)) break;
        fs::Node x = namei(a[0], fs::CREATE | fs::NOFOLLOW, r);
        if (r.err) break;
        if (x.exists) r.err = EEXIST_;
        else if ((a[1] & IFMT_) != 0 && (a[1] & IFMT_) != IFREG_) r.err = EPERM_;
        else {
            std::string host = x.host_new();
            int h = open(host.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
            if (h < 0) r.err = v7errno(errno);
            else {
                close(h);
                new_inode(x, host, a[1] & 07777);
            }
        }
        break;
    }
    case 15: {                              // chmod
        fs::Node x;
        Stat211 st;
        if (named(a[0], fs::LOOKUP, x, st, r) && host_object(x, r)) change_mode(x.elem().host, st, a[1], r);
        break;
    }
    case 124: {                             // fchmod
        std::string host;
        Stat211 st;
        if (of_fd(a.i(0), host, st, r)) change_mode(host, st, a[1], r);
        break;
    }
    case 16: {                              // chown: a symbolic link itself
        fs::Node x;
        Stat211 st;
        if (named(a[0], fs::LOOKUP | fs::NOFOLLOW, x, st, r) && host_object(x, r))
            change_owner(record(x.elem().host, false), st, a[1], a[2], r);
        break;
    }
    case 123: {                             // fchown
        std::string host;
        Stat211 st;
        if (of_fd(a.i(0), host, st, r)) change_owner(record(host, true), st, a[1], a[2], r);
        break;
    }
    case 17: {                              // chflags
        fs::Node x;
        Stat211 st;
        if (named(a[0], fs::LOOKUP, x, st, r) && host_object(x, r)) change_flags(record(x.elem().host, false), st, a[1], r);
        break;
    }
    case 18: {                              // fchflags
        std::string host;
        Stat211 st;
        if (of_fd(a.i(0), host, st, r)) change_flags(record(host, true), st, a[1], r);
        break;
    }
    case 19: {                              // lseek
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        if (f->kind == FD_PIPE) {
            r.err = ESPIPE_;
            break;
        }
        int32_t off = int32_t(a.l(1));
        if (a.i(3) < 0 || a.i(3) > 2) {
            r.err = EINVAL_;
            break;
        }
        if (f->kind != FD_FILE && f->kind != FD_DIR) {
            r.lng(uint32_t(off));
            break;
        }
        if (f->kind == FD_DIR) {
            NameLock lock;                  // not held: see sys_file()
            dir_refresh(*f);
        }
        off_t at = lseek(f->h, off, a.i(3) == 0 ? SEEK_SET : a.i(3) == 1 ? SEEK_CUR : SEEK_END);
        if (at < 0) r.err = v7errno(errno);
        else r.lng(uint32_t(at));
        break;
    }
    case 28: {                              // statfs
        fs::Node x = namei(a[0], fs::LOOKUP, r);
        if (!r.err) do_statfs(x.path, a[1], r);
        break;
    }
    case 29: {                              // fstatfs
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        if ((f->kind != FD_FILE && f->kind != FD_DIR) || f->path.empty()) r.err = EINVAL_;
        else do_statfs(f->path, a[1], r);
        break;
    }
    case 30: {                              // getfsstat: the root only
        int max = a.i(1) / 232;
        if (a[0] && max >= 1) {
            fs::Path root = fs::global_root();
            do_statfs(root, a[0], r);
        }
        r.one(uint16_t(a[0] && max < 1 ? 0 : 1));
        break;
    }
    case 33: {                              // access: with the real ids, along the whole path
        uint16_t euid = P->euid, egid = L.groups[0];
        P->euid = P->uid;
        L.groups[0] = P->gid;
        fs::Node x;
        Stat211 st;
        if (named(a[0], fs::LOOKUP, x, st, r))
            for (unsigned bit : {4u, 2u, 1u})
                if ((a[1] & bit) && !allowed(st, bit << 6)) r.err = EACCES_;
        P->euid = euid;
        L.groups[0] = egid;
        break;
    }
    case 36: break;                         // sync: the host writes back itself
    case 38: case 40: {                     // stat, lstat
        fs::Node x;
        Stat211 st;
        if (named(a[0], n == 40 ? fs::LOOKUP | fs::NOFOLLOW : fs::LOOKUP, x, st, r)) put_stat(st, a[1], r);
        break;
    }
    case 62:                                // fstat
        if (Fd* f = getf(a.i(0), r)) {
            Stat211 st;
            if (!fd_stat(*f, st)) r.err = EBADF_;
            else put_stat(st, a[1], r);
        }
        break;
    case 41: {                              // dup; with bits above 077 it is the dup2 of old programs
        int fd = a[0] & 077, i;
        Fd* f = getf(fd, r);
        if (!f) break;
        if (a[0] & ~077u) {
            uint16_t j = 0;
            gword(uint16_t(P->cpu.r(15) + 4), j);
            if (int16_t(j) < 0 || j >= BSD_NOFILE) r.err = EBADF_;
            else if (int(j) == fd) r.one(j);
            else dupit(j, *f, r);
        } else if ((i = ufalloc(0, r)) >= 0) {
            dupit(i, *f, r);
        }
        break;
    }
    case 90: {                              // dup2
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        if (a.i(1) < 0 || a.i(1) >= BSD_NOFILE) r.err = EBADF_;
        else if (a.i(1) == a.i(0)) r.one(a[1]);
        else dupit(a.i(1), *f, r);
        break;
    }
    case 42: {                              // pipe
        int rd = ufalloc(0, r);
        if (rd < 0) break;
        int wr = ufalloc(rd + 1, r);
        if (wr < 0) break;
        int h[2];
        if (pipe(h)) {
            r.err = v7errno(errno);
            break;
        }
        fcntl(h[0], F_SETPIPE_SZ, 4096);
        P->fd[rd] = Fd();
        P->fd[wr] = Fd();
        P->fd[rd].h = move_high(h[0]);
        P->fd[wr].h = move_high(h[1]);
        P->fd[rd].kind = P->fd[wr].kind = FD_PIPE;
        P->fd[rd].acc = 1;
        P->fd[wr].acc = 2;
        r.two(uint16_t(rd), uint16_t(wr));
        break;
    }
    case 57: do_symlink(a, r); break;
    case 58: do_readlink(a, r); break;
    case 60:
        r.one(P->cmask);
        P->cmask = a[0] & 07777;
        break;
    case 65: do_select(a, true, r); break;
    case 93: do_select(a, false, r); break;
    case 92: {                              // fcntl
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        int arg = a.i(2);
        switch (a.i(1)) {
        case 0: {                           // F_DUPFD
            if (arg < 0 || arg >= BSD_NOFILE) {
                r.err = EINVAL_;
                break;
            }
            int i = ufalloc(arg, r);
            if (i >= 0) dupit(i, *f, r);
            break;
        }
        case 1: r.one(f->cloexec); break;
        case 2: f->cloexec = arg & 1; break;
        case 3: {                           // F_GETFL: OFLAGS(f_flag)
            int fl = fcntl(f->h, F_GETFL);
            unsigned v = f->acc ? f->acc - 1u : 3u;
            if (fl >= 0 && (fl & O_NONBLOCK)) v |= O_NONBLOCK_;
            if (fl >= 0 && (fl & O_APPEND)) v |= O_APPEND_;
            r.one(uint16_t(v));
            break;
        }
        case 4: {                           // F_SETFL
            int fl = fcntl(f->h, F_GETFL) & ~(O_NONBLOCK | O_APPEND);
            if (arg & O_NONBLOCK_) fl |= O_NONBLOCK;
            if (arg & O_APPEND_) fl |= O_APPEND;
            if (fcntl(f->h, F_SETFL, fl)) r.err = v7errno(errno);
            break;
        }
        case 5: case 6:                     // F_GETOWN, F_SETOWN: of the terminal
            if (f->kind != FD_TTY) r.err = ENOTTY_;
            else if (a.i(1) == 5) r.one(uint16_t(sh().tty.pgrp));
            else sh().tty.pgrp = arg < 0 ? -arg : arg;
            break;
        default: r.err = EINVAL_;
        }
        break;
    }
    case 95:                                // fsync
        if (Fd* f = getf(a.i(0), r)) {
            if (f->kind != FD_FILE && f->kind != FD_DIR) r.err = EINVAL_;
        }
        break;
    case 120: case 121: {                   // readv, writev
        std::vector<Vec> v;
        if (!fetch_iov(a[1], a[2], v, r)) break;
        if (n == 120) do_read(a.i(0), v, r);
        else do_write(a.i(0), v, r);
        break;
    }
    case 128: do_rename(a, r); break;
    case 129: {                             // truncate
        fs::Node x;
        Stat211 st;
        if (!named(a[0], fs::LOOKUP, x, st, r) || !host_object(x, r)) break;
        if ((st.mode & IFMT_) == IFDIR_) r.err = EISDIR_;
        else if (!allowed(st, 0200)) r.err = EACCES_;
        else do_truncate(x.elem().host, -1, st, int32_t(a.l(1)), r);
        break;
    }
    case 130: {                             // ftruncate
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        std::string host;
        Stat211 st;
        if (f->kind != FD_FILE || !(f->acc & 2)) r.err = EINVAL_;
        else if (of_fd(a.i(0), host, st, r)) do_truncate(host, f->h, st, int32_t(a.l(1)), r);
        break;
    }
    case 131: {                             // flock
        Fd* f = getf(a.i(0), r);
        if (!f) break;
        int how = a.i(1);
        if (f->kind != FD_FILE) {
            r.err = EOPNOTSUPP_;
            break;
        }
        if (how & 8) {
            flock(f->h, LOCK_UN);
            break;
        }
        if (!(how & 3)) break;
        while (flock(f->h, (how & 2 ? LOCK_EX : LOCK_SH) | LOCK_NB)) {
            if (errno != EWOULDBLOCK) {
                r.err = v7errno(errno);
                break;
            }
            if (how & 4) {
                r.err = EWOULDBLOCK_;
                break;
            }
            if ((r.err = block_for(nullptr, 0, 20000, nullptr))) break;
        }
        break;
    }
    case 136: {                             // mkdir
        fs::Node x = namei(a[0], fs::CREATE | fs::NOFOLLOW, r);
        if (r.err) break;
        if (x.exists) {
            r.err = EEXIST_;
            break;
        }
        std::string host = x.host_new();
        if (mkdir(host.c_str(), 0700)) r.err = v7errno(errno);
        else new_inode(x, host, a[1] & 0777);
        break;
    }
    case 137: do_rmdir(a[0], r); break;
    case 138: do_utimes(a, r); break;
    default: r.err = EINVAL_; break;
    }
}

}  // namespace bsd
