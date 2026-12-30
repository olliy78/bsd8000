/* sigaction, sigprocmask, sigpending, sigsuspend, sigaltstack, sigstack, kill and what a handler gets */
#include <signal.h>
#include "z8ctx.h"
#include <sys/types.h>

int count, order[8], gotsig, gotcode, onalt, context_ok, probe_sp;
long got_mask;
char altstack[1024];
struct sigaction sa, old;
struct sigaltstack ss, oss;
struct sigstack so;

handler(sig, code, scp)
struct z8ctx *scp;
{
	int here;

	gotsig = sig;
	gotcode = code;
	if (count < 8)
		order[count++] = sig;
	onalt = (char *)&here > altstack && (char *)&here < altstack + sizeof altstack;
	context_ok = scp->zc_sp != 0 && scp->zc_pc != 0 && scp->zc_onstack == 0;
	got_mask = scp->zc_mask;
	sigprocmask(SIG_BLOCK, (long *)0, &got_mask);
}

set(sig, fn, mask, flags)
long mask;
int (*fn)();
{
	sa.sa_handler = fn;
	sa.sa_mask = mask;
	sa.sa_flags = flags;
	return (sigaction(sig, &sa, &old));
}

main()
{
	long m, o;
	int me, i, n;

	me = getpid();
	c("sigaction", set(SIGUSR1, handler, sigmask(SIGUSR2), 0));
	p("was default", (long)(old.sa_handler == SIG_DFL));
	c("kill", kill(me, SIGUSR1));
	p("signal", (long)gotsig);
	p("code", (long)gotcode);
	p("context", (long)context_ok);
	p("mask in the handler", got_mask);
	c("sigprocmask", sigprocmask(SIG_BLOCK, (long *)0, &o));
	p("mask after", o);
	c("sigaction kill", set(SIGKILL, handler, 0L, 0));
	c("sigaction stop", set(SIGSTOP, handler, 0L, 0));
	c("sigaction 0", set(0, handler, 0L, 0));
	c("sigaction 32", set(32, handler, 0L, 0));
	c("sigaction efault", sigaction(SIGHUP, (struct sigaction *)0x8000, &old));
	c("ask for kill", sigaction(SIGKILL, (struct sigaction *)0, &old));

	/* blocked signals wait; they are delivered in the order of their numbers, so the handler delivered last runs first */
	set(SIGUSR2, handler, sigmask(SIGUSR1), 0);
	set(SIGHUP, handler, 0L, 0);
	m = sigmask(SIGUSR1) | sigmask(SIGUSR2) | sigmask(SIGHUP) | sigmask(SIGKILL) | sigmask(SIGSTOP);
	sigprocmask(SIG_SETMASK, &m, &o);
	sigprocmask(SIG_BLOCK, (long *)0, &o);
	p("kill and stop cannot be blocked", (long)((o & (sigmask(SIGKILL)|sigmask(SIGSTOP))) == 0));
	count = 0;
	kill(me, SIGUSR2);
	kill(me, SIGUSR1);
	kill(me, SIGHUP);
	kill(me, SIGHUP);
	p("arrived", (long)count);
	c("sigpending", sigpending(&o));
	p("pending", (long)(o == (sigmask(SIGUSR1) | sigmask(SIGUSR2) | sigmask(SIGHUP))));
	m = 0;
	c("sigsuspend", sigsuspend(&m));
	p("arrived", (long)count);
	for (i = 0; i < count; i++)
		p(" signal", (long)order[i]);
	sigprocmask(SIG_BLOCK, (long *)0, &o);
	p("mask is back", (long)(o == (sigmask(SIGUSR1) | sigmask(SIGUSR2) | sigmask(SIGHUP))));
	m = 0;
	c("sigprocmask bad", sigprocmask(9, &m, &o));
	sigprocmask(SIG_SETMASK, &m, &o);

	/* ignored: nothing pending */
	m = sigmask(SIGHUP);
	sigprocmask(SIG_BLOCK, &m, &o);
	kill(me, SIGHUP);
	set(SIGHUP, SIG_IGN, 0L, 0);
	sigpending(&o);
	p("ignored is dropped", (long)(o == 0));
	sigprocmask(SIG_UNBLOCK, &m, &o);

	/* sigwait takes a pending signal without its handler */
	m = sigmask(SIGUSR1);
	sigprocmask(SIG_BLOCK, &m, &o);
	kill(me, SIGUSR1);
	count = 0;
	n = 0;
	c("sigwait", sigwait(&m, &n));
	p("signal", (long)n);
	p("handler did not run", (long)(count == 0));
	c("sigwait efault", sigwait((long *)0x8000, &n));
	sigprocmask(SIG_UNBLOCK, &m, &o);

	/* a signal without handler and without a name of its own ends the process; SIGSYS of a call that is not there */
	if (fork() == 0) {
		nosys8();
		exit(0);
	}
	wait(&i);
	p("status of nosys", (long)(i & 0177));
	set(SIGSYS, SIG_IGN, 0L, 0);
	c("nosys ignored", nosys8());

	/* the alternate stack */
	ss.ss_base = altstack;
	ss.ss_size = 64;
	ss.ss_flags = 0;
	c("stack too small", sigaltstack(&ss, &oss));
	ss.ss_size = sizeof altstack;
	c("sigaltstack", sigaltstack(&ss, &oss));
	p("was disabled", (long)((oss.ss_flags & SA_DISABLE) != 0));
	set(SIGUSR1, handler, 0L, SA_ONSTACK);
	onalt = 0;
	kill(me, SIGUSR1);
	p("on the alternate stack", (long)onalt);
	set(SIGUSR2, handler, 0L, 0);
	kill(me, SIGUSR2);
	p("without SA_ONSTACK", (long)onalt);
	sigaltstack((struct sigaltstack *)0, &oss);
	p("size", (long)oss.ss_size);
	p("flags", (long)oss.ss_flags);
	c("sigstack", sigstack((struct sigstack *)0, &so));
	p("base", (long)(so.ss_sp == altstack));
	c("sigstack efault", sigstack((struct sigstack *)0x8000, &so));

	/* a handler is not reset when it runs */
	sigaction(SIGUSR1, (struct sigaction *)0, &old);
	p("still caught", (long)(old.sa_handler == handler));
	p("flags", (long)old.sa_flags);
	exit(0);
}
