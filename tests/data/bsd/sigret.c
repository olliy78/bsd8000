/* sigreturn: the context of the handler is what the program goes on with; forged contexts are refused */
#include <signal.h>
#include "z8ctx.h"
#include <sys/types.h>

struct z8ctx forged;
int mode;
int reached;

handler(sig, code, scp)
struct z8ctx *scp;
{
	if (mode == 1) {
		scp->zc_r[2] = 42;		/* the result of the kill() */
		scp->zc_mask = sigmask(SIGHUP) | sigmask(SIGKILL);
		scp->zc_ps &= ~0x80;		/* carry clear: no error */
	}
}

main()
{
	int me, v;
	long m;
	struct sigaction sa;

	me = getpid();
	sa.sa_handler = handler;
	sa.sa_mask = 0;
	sa.sa_flags = 0;
	sigaction(SIGUSR1, &sa, (struct sigaction *)0);
	mode = 1;
	v = kill(me, SIGUSR1);
	p("result from the context", (long)v);
	sigprocmask(SIG_BLOCK, (long *)0, &m);
	p("mask from the context", (long)(m == sigmask(SIGHUP)));
	m = 0;
	sigprocmask(SIG_SETMASK, &m, (long *)0);

	/* system mode, vectored and not vectored interrupts, the reserved bits */
	try("system mode", 0x4000);
	try("interrupts", 0x1800);
	try("segmented", 0x8000);
	try("reserved", 0x0100);
	try("extended mode", 0x2000);
	try("low bits", 0x0001);
	c("efault", sigreturn((struct z8ctx *)0x8000));
	c("odd", sigreturn((struct z8ctx *)((char *)&forged + 1)));
	p("never there", (long)reached);
	p("still alive", (long)(getpid() == me));
	exit(0);
}

try(name, bits)
char *name;
{
	forged.zc_ps = bits;
	forged.zc_pc = 0;
	forged.zc_sp = 0;
	forged.zc_mask = -1L;
	c(name, sigreturn(&forged));
}
