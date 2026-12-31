/* times of the kernel at the clock of the machine (tests/test_kernel_measure.py): one line "name microseconds" */
#include "t.h"
#include <sys/time.h>

int	ovsw();

long
now()
{
	struct timeval t;

	gettimeofday(&t, (struct timezone *)0);
	return (t.tv_sec * 1000000L + t.tv_usec);
}

report(name, start, n)
	char *name;
	long start;
	int n;
{
	printf("%s %ld\n", name, (now() - start) / n);
	fflush(stdout);
}

nothing()
{
}

main(argc, argv)
char **argv;
{
	register int i;
	long t;
	int p[2], q[2], pid;
	char c, *a[3];

	if (argc > 1)
		_exit(0);
	t = now();
	for (i = 0; i < 10000; i++)
		nothing();
	report("call", t, 10000);
	t = now();
	for (i = 0; i < 4000; i++)
		getpid();
	report("syscall", t, 4000);
	t = now();
	for (i = 0; i < 10000; i++)
		ovsw(1 + (i & 1));		/* every call changes the overlay */
	report("overlay", t, 10000);
	ovsw(0);
	t = now();
	for (i = 0; i < 100; i++) {
		if (fork() == 0)
			_exit(0);
		wait((int *)0);
	}
	report("fork", t, 100);
	t = now();
	for (i = 0; i < 200; i++) {
		if (vfork() == 0)
			_exit(0);
		wait((int *)0);
	}
	report("vfork", t, 200);
	a[0] = "bench";
	a[1] = "x";
	a[2] = 0;
	t = now();
	for (i = 0; i < 100; i++) {
		if (vfork() == 0) {
			execv("/bin/bench", a);
			_exit(1);
		}
		wait((int *)0);
	}
	report("vforkexec", t, 100);
	/* one byte through a pipe and back, in one process and between two */
	pipe(p);
	pipe(q);
	c = 'x';
	t = now();
	for (i = 0; i < 1000; i++) {
		write(p[1], &c, 1);
		read(p[0], &c, 1);
	}
	report("pipe", t, 1000);
	if ((pid = fork()) == 0) {
		close(p[1]);
		while (read(p[0], &c, 1) == 1)
			write(q[1], &c, 1);
		_exit(0);
	}
	t = now();
	for (i = 0; i < 500; i++) {
		write(p[1], &c, 1);
		read(q[0], &c, 1);
	}
	report("pingpong", t, 500);
	close(p[1]);
	wait((int *)0);
	exit(0);
}
