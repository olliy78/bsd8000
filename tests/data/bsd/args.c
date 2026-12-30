/* 0 to 6 argument words, long arguments and results, the registers after a call */
#include <sys/types.h>
#include <sys/file.h>
#include <sys/time.h>

long lseek();
extern int regs[], regsp, regsq;

main()
{
	int fd, mib[2];
	int n;
	char host[32];
	long mask;
	struct timeval tv;

	c("sync/0", sync());				/* no word */
	c("umask/1", umask(022));			/* 1 */
	c("access/2", access("/", 0));			/* 2 */
	fd = open("/tmp/a", O_RDWR|O_CREAT, 0666);	/* 3 */
	c("open/3", fd);
	r("lseek/4", lseek(fd, 100000L, L_SET));	/* 4, a long argument and result */
	r("lseek/back", lseek(fd, -1L, L_INCR));
	r("lseek/bad", lseek(fd, -200000L, L_SET));
	c("write", write(fd, "x", 1));
	r("lseek/end", lseek(fd, 0L, L_XTND));
	tv.tv_sec = 0;
	tv.tv_usec = 1000;
	c("select/5", select(0, (long *)0, (long *)0, (long *)0, &tv));
	mask = 0;
	c("pselect/6", pselect(0, (long *)0, (long *)0, (long *)0, (struct timespec *)&tv, &mask));
	mib[0] = 1;					/* CTL_KERN */
	mib[1] = 18;					/* KERN_NGROUPS */
	n = sizeof host;
	c("sysctl/6", __sysctl(mib, 2, host, &n, (char *)0, 0));
	p("size", (long)n);
	p("ngroups", (long)*(int *)host);
	c("sysctl/short", __sysctl(mib, 1, host, &n, (char *)0, 0));

	/* r0, r1, r3 to r13 and r15 after a call that succeeds and after one that fails */
	regchk();
	check("ok", regs, 0);
	check("error", regs + 16, 9);
	p("sp", (long)(regsp - regsq));
	exit(0);
}

check(name, x, r2)
char *name;
register int *x;
{
	register int i, bad;

	bad = 0;
	for (i = 0; i < 14; i++)
		if (i != 2 && x[i] != 0x1000 + i)
			bad |= 1 << i;
	out(name);
	p(" changed registers", (long)bad);
	out(name);
	p(" r2", (long)(x[2] == r2 ? 1 : x[2]));
}
