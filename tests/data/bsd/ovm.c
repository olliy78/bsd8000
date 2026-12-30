/* overlays: a handler in one overlay interrupts a function of another one; sc #255 with a wrong number */
#include <signal.h>
#include "z8ctx.h"

extern int errno;
int ovno, forge;

on(ov, scp)
struct z8ctx *scp;
{
	ovno = scp->zc_ovno;
	if (forge)
		scp->zc_ovno = 9;
}

main()
{
	int handler(), st;
	struct sigaction sa;

	p("raw none", (long)ovsw(0));
	sa.sa_handler = handler;
	sa.sa_mask = 0;
	sa.sa_flags = 0;
	c("sigaction", sigaction(SIGUSR1, &sa, (struct sigaction *)0));
	p("in first", (long)first(3));
	p("interrupted overlay", (long)ovno);
	p("mapped afterwards", (long)ovsw(0));
	kill(getpid(), SIGUSR1);
	p("interrupted base", (long)ovno);
	if (fork() == 0) {
		ovsw(9);
		_exit(1);
	}
	wait(&st);
	p("wrong number: signal", (long)(st & 0177));
	if (fork() == 0) {
		forge = 1;
		errno = 0;
		kill(getpid(), SIGUSR1);
		_exit(errno);
	}
	wait(&st);
	/* sigtramp ends the program when sigreturn fails (PL500: iot) */
	p("forged number: killed", (long)((st & 0177) != 0));
	exit(0);
}

exit(n)
{
	_exit(n);
}
