/* vfork: the child runs in the data space of the parent, which waits until it has called exec or exit */
#include <sys/types.h>

int global = 1;
char *args[3];

main(argc, argv)
char **argv;
{
	int pid, st, fd[2], n;
	int local;
	char b[32];
	long i;

	if (argc > 1) {
		s("executed", argv[1]);
		exit(7);
	}
	local = 1;
	pipe(fd);
	pid = vfork();
	if (pid == 0) {
		for (i = 0; i < 50000L; i++)
			;
		global = 2;
		local = 3;
		write(fd[1], "child first\n", 12);
		_exit(5);
	}
	write(fd[1], "then parent\n", 12);
	n = read(fd[0], b, 24);
	write(1, b, n);
	p("global", (long)global);
	p("local", (long)local);
	wait(&st);
	p("status", (long)(st >> 8));

	pid = vfork();
	if (pid == 0) {
		args[0] = "vfork";
		args[1] = "by-vfork";
		args[2] = 0;
		global = 4;
		execv(argv[0], args);
		_exit(99);
	}
	wait(&st);		/* first: the parent goes on as soon as the child has called exec */
	p("after exec", (long)global);
	p("status", (long)(st >> 8));

	/* a failed exec: the child goes on */
	pid = vfork();
	if (pid == 0) {
		c("exec missing", execv("/nowhere", args));
		global = 6;
		_exit(1);
	}
	p("after failed exec", (long)global);
	wait(&st);
	p("status", (long)(st >> 8));

	/* the memory the child takes stays */
	p("break", (long)vfork_brk());
	exit(0);
}

extern char end[];

vfork_brk()
{
	int st;

	if (vfork() == 0) {
		brk((char *)0x4000);
		*(int *)0x3000 = 1234;
		_exit(0);
	}
	wait(&st);
	return (*(int *)0x3000);
}
