/* fork, wait4, exit, getpid, getppid, rusage, kill of a child */
#include <sys/types.h>
#include <sys/time.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <signal.h>

struct rusage ru;
int global = 1;

main()
{
	int pid, me, st, n, fd[2];
	long i;
	char b;

	me = getpid();
	p("parent of children", (long)me > 1L ? 1L : 0L);
	pid = fork();
	if (pid == 0) {
		global = 2;
		p("child: parent is right", (long)(getppid() == me));
		p("child: own pid", (long)(getpid() != me));
		exit(3);
	}
	n = wait4(pid, &st, 0, &ru);	/* first: the child prints at the same time */
	p("pid", (long)(pid > 0 && pid != me));
	p("wait", (long)(n == pid));
	p("status", (long)st);
	p("parent keeps its data", (long)global);
	c("wait without child", wait4(-1, &st, 0, (struct rusage *)0));
	c("wait for nobody", wait4(30000, &st, 0, (struct rusage *)0));

	/* WNOHANG, then a signal ends the child */
	pipe(fd);
	pid = fork();
	if (pid == 0) {
		close(fd[1]);
		read(fd[0], &b, 1);
		exit(0);
	}
	c("wnohang", wait4(pid, &st, WNOHANG, (struct rusage *)0));
	c("kill", kill(pid, SIGTERM));
	p("wait", (long)(wait4(0, &st, 0, (struct rusage *)0) == pid));
	p("status", (long)st);
	c("kill gone", kill(pid, 0));
	c("kill bad signal", kill(me, 32));
	c("kill self with 0", kill(me, 0));
	close(fd[0]);
	close(fd[1]);

	/* the time of a child is counted */
	pid = fork();
	if (pid == 0) {
		for (i = 0; i < 200000L; i++)
			;
		exit(0);
	}
	wait4(pid, &st, 0, &ru);
	p("child used time", (long)(ru.ru_utime.tv_sec > 0 || ru.ru_utime.tv_usec > 0));
	c("getrusage", getrusage(RUSAGE_CHILDREN, &ru));
	p("children", (long)(ru.ru_utime.tv_sec > 0 || ru.ru_utime.tv_usec > 0));
	c("getrusage bad", getrusage(5, &ru));
	c("wait4 efault", fork_and_wait());

	/* several children, collected in any order */
	for (n = 0; n < 4; n++)
		if (fork() == 0)
			exit(n);
	for (n = 0, i = 0; wait4(-1, &st, 0, (struct rusage *)0) > 0; n++)
		i += st >> 8;
	p("children", (long)n);
	p("sum", i);
	exit(0);
}

fork_and_wait()
{
	if (fork() == 0)
		exit(0);
	return (wait4(-1, (int *)0x8000, 0, (struct rusage *)0));
}
