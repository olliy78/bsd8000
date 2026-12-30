/*
 * setjmp, longjmp and signals (plan M1.6).  Every check prints "ok NAME" or "FAIL NAME ...".  With an argument only the
 * check of that name runs.
 */
#include <stdio.h>
#include <setjmp.h>
#include <signal.h>
#include <errno.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>

jmp_buf	env, env2;
char	alt[4096];
int	hits, onalt, bad;
long	sum;

void
report(name, ok, a, b)
char *name;
int ok, a, b;
{
	if (ok)
		printf("ok %s\n", name);
	else
		printf("FAIL %s %d %d\n", name, a, b);
	fflush(stdout);
}

/* uses register variables of its own, so that the registers of its callers lie in its frame */
void
deep(n, value)
int n, value;
{
	register int a, b, c, d, e, f;
	int keep[3];

	a = n + 100; b = n + 200; c = n + 300; d = n + 400; e = n + 500; f = n + 600;
	keep[0] = a; keep[1] = b; keep[2] = f;
	if (n > 0)
		deep(n - 1, value);
	else
		longjmp(env, value);
	if (keep[0] != a || keep[1] != b || c + d + e < 0 || keep[2] != f)
		printf("FAIL deep\n");
}

void
plain()
{
	int v;

	v = setjmp(env);
	if (v == 0)
		longjmp(env, 7);
	report("value", v == 7, v, 0);
	v = setjmp(env);
	if (v == 0)
		longjmp(env, 0);
	report("zero", v == 1, v, 0);
	v = _setjmp(env);
	if (v == 0)
		_longjmp(env, 9);
	report("_value", v == 9, v, 0);
}

void
registers()
{
	register int a, b, c, d, e, f;
	int x, round;
	volatile int count;

	count = 0;
	a = 11; b = 12; c = 13; d = 14; e = 15; f = 16;
	x = 17;
	if (setjmp(env) == 0) {
		a = 21; b = 22; c = 23; d = 24; e = 25; f = 26; x = 27;
		deep(30, 1);
	}
	report("registers", a == 21 && b == 22 && c == 23 && d == 24 && e == 25 && f == 26, a, f);
	report("local", x == 27, x, 0);
	for (round = 0; round < 50; round++) {
		if (setjmp(env) == 0) {
			count++;
			deep(round % 7, 2);
		}
		if (a != 21 || f != 26)
			break;
	}
	report("repeat", round == 50 && count == 50, round, count);
}

int
handler(sig)
int sig;
{
	int here;

	hits++;
	onalt = (char *)&here >= alt && (char *)&here < alt + sizeof alt;
	longjmp(env, sig);
}

int
_handler(sig)
int sig;
{
	hits++;
	_longjmp(env, sig);
}

void
fromhandler()
{
	int v, k;

	hits = 0;
	for (k = 0; k < 4; k++) {
		signal(SIGUSR1, handler);
		v = setjmp(env);
		if (v == 0) {
			kill(getpid(), SIGUSR1);
			sleep(1);
			report("fromhandler", 0, k, hits);
			return;
		}
		if (v != SIGUSR1 || (sigblock(0L) & sigmask(SIGUSR1))) {
			report("fromhandler", 0, v, (int)sigblock(0L));
			return;
		}
	}
	report("fromhandler", hits == 4, hits, 0);
	/* _longjmp leaves the mask as it was in the handler */
	signal(SIGUSR1, _handler);
	if (_setjmp(env) == 0) {
		kill(getpid(), SIGUSR1);
		sleep(1);
	}
	report("_fromhandler", (sigblock(0L) & sigmask(SIGUSR1)) != 0, hits, 0);
	sigsetmask(0L);
	/* setjmp keeps the mask that was set at its call */
	sigsetmask(sigmask(SIGUSR2));
	if (setjmp(env) == 0) {
		sigsetmask(sigmask(SIGHUP));
		longjmp(env, 1);
	}
	report("mask", sigblock(0L) == sigmask(SIGUSR2), (int)sigblock(0L), 0);
	sigsetmask(0L);
}

void
altstack()
{
	struct sigaltstack ss, old;
	struct sigaction sa;
	int v, k, good;

	ss.ss_base = alt;
	ss.ss_size = sizeof alt;
	ss.ss_flags = 0;
	if (sigaltstack(&ss, (struct sigaltstack *)0) < 0) {
		report("altstack", 0, errno, 0);
		return;
	}
	memset((char *)&sa, 0, sizeof sa);
	sa.sa_handler = handler;
	sa.sa_flags = SA_ONSTACK;
	sigaction(SIGUSR1, &sa, (struct sigaction *)0);
	hits = 0;
	good = 0;
	for (k = 0; k < 5; k++) {
		v = setjmp(env);
		if (v == 0) {
			kill(getpid(), SIGUSR1);
			sleep(1);
			break;
		}
		sigaltstack((struct sigaltstack *)0, &old);
		if (onalt && !(old.ss_flags & SA_ONSTACK))
			good++;
	}
	report("altstack", good == 5 && hits == 5, good, hits);
}

/* many short calls: a signal can arrive anywhere in the prologue and epilogue */
int	leaf(x) { return (x + 1); }
int	two(x) { return (leaf(x) + 1); }
int	three(x) { return (two(leaf(x))); }

int
jumper(sig)
int sig;
{
	hits++;
	_longjmp(env, 1);
}

void
storm()
{
	register int i, r;
	int child, target, parent, k;
	long spin;

	hits = 0;
	target = 1000;
	signal(SIGUSR1, jumper);
	sigblock(sigmask(SIGUSR1));
	parent = getpid();
	/* signals at all phases of the calls of the parent: the child sends them, in ever changing distances */
	if ((child = fork()) == 0) {
		sigsetmask(0L);
		signal(SIGUSR1, SIG_IGN);
		for (k = 0; kill(parent, SIGUSR1) == 0; k = (k + 7) % 101)
			for (spin = 0; spin < k; spin++)
				;
		_exit(0);
	}
	r = 5;
	if (_setjmp(env)) {
		if (hits >= target) {
			signal(SIGUSR1, SIG_IGN);
			kill(child, SIGKILL);
			wait((int *)0);
			report("storm", r == 5, r, hits);
			return;
		}
	}
	sigsetmask(0L);
	for (;;)
		for (i = 0; i < 1000; i++)
			if (three(i) != i + 3)
				report("storm", 0, i, hits);
}

int
alarmed(sig)
int sig;
{
	hits++;
}

void
restart()
{
	int fd[2], n, pid;
	char c;
	struct sigaction sa;

	/* without restart: EINTR */
	pipe(fd);
	memset((char *)&sa, 0, sizeof sa);
	sa.sa_handler = alarmed;
	sigaction(SIGALRM, &sa, (struct sigaction *)0);
	hits = 0;
	alarm(1);
	errno = 0;
	n = read(fd[0], &c, 1);
	report("interrupted", n == -1 && errno == EINTR && hits == 1, n, errno);
	/* with restart: the read goes on until the child writes */
	sa.sa_flags = SA_RESTART;
	sigaction(SIGALRM, &sa, (struct sigaction *)0);
	hits = 0;
	if ((pid = fork()) == 0) {
		sleep(2);
		write(fd[1], "y", 1);
		_exit(0);
	}
	alarm(1);
	n = read(fd[0], &c, 1);
	report("restarted", n == 1 && c == 'y' && hits == 1, n, errno);
	wait((int *)0);
	/* signal() of 4.3 restarts, siginterrupt() stops that */
	signal(SIGALRM, alarmed);
	siginterrupt(SIGALRM, 1);
	alarm(1);
	errno = 0;
	n = read(fd[0], &c, 1);
	report("siginterrupt", n == -1 && errno == EINTR, n, errno);
}

void
suspend()
{
	signal(SIGALRM, alarmed);
	hits = 0;
	sigblock(sigmask(SIGALRM));
	alarm(1);
	sigpause(0L);
	report("sigpause", hits == 1 && (sigblock(0L) & sigmask(SIGALRM)), hits, 0);
	sigsetmask(0L);
}

struct test {
	char	*name;
	void	(*fn)();
} tests[] = {
	{ "plain", plain }, { "registers", registers }, { "fromhandler", fromhandler }, { "altstack", altstack },
	{ "storm", storm }, { "restart", restart }, { "suspend", suspend }, { 0, 0 }
};

int
main(argc, argv)
int argc;
char **argv;
{
	struct test *t;

	for (t = tests; t->name; t++)
		if (argc < 2 || strcmp(argv[1], t->name) == 0)
			(*t->fn)();
	printf("end\n");
	return (0);
}
