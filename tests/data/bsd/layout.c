/* sizes and offsets of the structures m8krun reads and writes, as our compiler lays out the headers of this tree */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/dir.h>
#include <sys/time.h>
#include <sys/resource.h>
#include <sys/mount.h>
#include <sys/uio.h>
#include <sys/ioctl.h>
#include <signal.h>
#include "z8ctx.h"

#define OFF(t, m)	((long)(int)&((struct t *)0)->m)
#define SIZE(t)		((long)sizeof (struct t))

main()
{
	p("stat", SIZE(stat));
	p(" mode", OFF(stat, st_mode));
	p(" uid", OFF(stat, st_uid));
	p(" size", OFF(stat, st_size));
	p(" mtime", OFF(stat, st_mtime));
	p(" blksize", OFF(stat, st_blksize));
	p(" flags", OFF(stat, st_flags));
	p("direct", SIZE(direct));
	p(" reclen", OFF(direct, d_reclen));
	p(" namlen", OFF(direct, d_namlen));
	p(" name", OFF(direct, d_name[0]));
	p("timeval", SIZE(timeval));
	p("itimerval", SIZE(itimerval));
	p("rlimit", SIZE(rlimit));
	p("rusage", SIZE(rusage));
	p(" nsignals", OFF(rusage, ru_nsignals));
	p("statfs", SIZE(statfs));
	p(" mntonname", OFF(statfs, f_mntonname[0]));
	p("iovec", SIZE(iovec));
	p("sgttyb", SIZE(sgttyb));
	p("tchars", SIZE(tchars));
	p("ltchars", SIZE(ltchars));
	p("winsize", SIZE(winsize));
	p("sigaction", SIZE(sigaction));
	p("sigaltstack", SIZE(sigaltstack));
	p("sigcontext", SIZE(z8ctx));
	p(" r", OFF(z8ctx, zc_r[0]));
	p(" pc", OFF(z8ctx, zc_pc));
	p(" ps", OFF(z8ctx, zc_ps));
	exit(0);
}
