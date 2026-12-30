/*
 * A signal at every instruction boundary of a workload that crosses the
 * overlays, delivered with ptrace: the traced child stops before the workload,
 * the parent steps one instruction at a time and at each one delivers SIGINT,
 * whose handler calls into other overlays, does setjmp/longjmp there and then
 * stops itself; the parent steps on until the child is back where it was.
 * argv[1]: "sweep" (the handler returns) or "jump N M" (for each step from N
 * to M a new child, whose handler leaves by longjmp).
 */
#define	SIGINT	2
#define	SIGTRAP	5
#define	UPC	0x3F8		/* the PC in the u area */
#define	USP	0x3F0		/* and r15 */

int top[3], inh[3];
int nsig, nbad, mode, done;
int a1(), a2(), b1(), b2(), c1(), ra(), rb(), rc(), hwork(), wwork();
int (*getsq())(), (*geta2())();

onint()
{
	signal(SIGINT, done ? (int (*)())1 : onint);
	if (done)
		return;
	nsig++;
	if (mode)
		longjmp(top, 1);
	if (hwork(nsig) != 1)
		nbad++;
	kill(getpid(), SIGTRAP);
}

jleave()
{
	longjmp(inh, 1);
}

long
work()
{
	register int i, r;
	long x;

	x = 0;
	for (i = 0; i < 3; i++) {
		r = a1(i) + b1(i);
		x = x * 31 + wwork(i) + r + ra(5) + c1(r);
	}
	return(x);
}

child()
{
	long v;
	int i;

	ptrace(0, 0, 0, 0);
	signal(SIGINT, onint);
	if (setjmp(top)) {
		/* the signal left the workload: all must work still */
		for (i = 0; i < 200; i++)
			if (hwork(i) != 1)
				nbad++;
		v = work();
		if (v != work())
			nbad++;
		printf("jumped %ld %d\n", v, nbad);
		exit(0);
	}
	kill(getpid(), SIGTRAP);
	v = work();
	/* what follows is not part of the sweep */
	done = 1;
	signal(SIGINT, (int (*)())1);
	printf("child %ld %d %d\n", v, nsig, nbad);
	exit(0);
}

int st;

stopped()
{
	if (wait(&st) < 0)
		return(0);
	return((st & 0377) == 0177);
}

parent(pid)
{
	int pc, sp, n;

	n = 0;
	if (!stopped())
		return(0);
	for (;;) {
		pc = ptrace(3, pid, UPC, 0);
		sp = ptrace(3, pid, USP, 0);
		ptrace(7, pid, 1, SIGINT);
		if (!stopped())
			break;
		while (ptrace(3, pid, UPC, 0) != pc || ptrace(3, pid, USP, 0) != sp) {
			ptrace(9, pid, 1, 0);
			if (!stopped())
				return(n);
		}
		n++;
		ptrace(9, pid, 1, 0);
		if (!stopped())
			break;
	}
	return(n);
}

main(argc, argv)
	char **argv;
{
	int pid, n, k, m, i;

	if (argv[1][0] == 'p') {		/* "plain": no tracing */
		printf("plain %ld\n", work());
		exit(0);
	}
	if (argv[1][0] == 's') {
		pid = fork();
		if (pid == 0)
			child();
		n = parent(pid);
		printf("positions %d status %d\n", n, st);
		exit(0);
	}
	mode = 1;
	k = atoi(argv[2]);
	m = atoi(argv[3]);
	for (i = k; i < m; i++) {
		pid = fork();
		if (pid == 0)
			child();
		if (!stopped())
			exit(3);
		for (n = 0; n < i; n++) {
			ptrace(9, pid, 1, 0);
			if (!stopped())
				exit(4);
		}
		ptrace(7, pid, 1, SIGINT);
		if (stopped() || st != 0) {
			printf("step %d: status %d\n", i, st);
			exit(5);
		}
	}
	printf("jumps %d\n", m - k);
	exit(0);
}
