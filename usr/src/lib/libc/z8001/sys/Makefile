# System calls (lib/libc/pdp/sys for the Z8001).  Read by tools/tc.py: PDPOBJS are sources of this directory (C or
# assembler); every other name gets a stub made from its number in <syscall.h>, as PL500 does with SYS.h:
# NORM* and LONG: result in r2 (rr2), C set: errno = r2, result -1.  ERROR: always an error.  NOERROR: cannot fail.
# The lists are those of pdp/sys/Makefile, with sigreturn, which the kernel handles completely (overlay included).

PDPOBJS= _exit.o brk.o execl.o execle.o execv.o fork.o pipe.o ptrace.o sbrk.o \
	setlogin.o sigaction.o vfork.o

NORM1= __sysctl.o accept.o access.o adjtime.o bind.o chdir.o chflags.o \
	chmod.o chown.o chroot.o close.o connect.o dup.o dup2.o \
	execve.o fchdir.o fchflags.o fchmod.o fchown.o fcntl.o flock.o fstat.o \
	fsync.o ftruncate.o getdtablesize.o getgroups.o getitimer.o \
	_getlogin.o getsockname.o \
	getpeername.o getpriority.o getrlimit.o getrusage.o getsockopt.o \
	gettimeofday.o ioctl.o kill.o killpg.o link.o listen.o lstat.o mkdir.o

NORM2=  mknod.o mount.o open.o pselect.o quota.o read.o readlink.o readv.o \
	reboot.o \
	recv.o recvfrom.o recvmsg.o rename.o rmdir.o select.o send.o sendmsg.o \
	sendto.o setgroups.o setitimer.o setpgrp.o setpriority.o setquota.o \
	setuid.o seteuid.o setgid.o setegid.o \
	setrlimit.o setsockopt.o settimeofday.o \
	shutdown.o sigaltstack.o socket.o socketpair.o stat.o symlink.o \
	sigprocmask.o sigstack.o sigwait.o \
	statfs.o fstatfs.o getfsstat.o \
	truncate.o umount.o unlink.o utimes.o wait4.o write.o writev.o

# generated with a second argument to SYSCALL of 'long'

LONG=	lseek.o

# generated with a second argument to SYSCALL of 'error'

ERROR= sigsuspend.o

# generated with a second argument to SYSCALL of 'noerror'

NOERROR= getgid.o getegid.o getpgrp.o getpid.o \
	getppid.o getuid.o geteuid.o profil.o sigpending.o sync.o \
	umask.o vhangup.o

SIGRET=	sigreturn.o
