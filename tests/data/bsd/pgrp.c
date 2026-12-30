/* process groups: setpgrp, getpgrp, killpg, stop and continue, SIGCHLD, orphans */
#include <sys/types.h>
#include <sys/time.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <signal.h>

int chld;

catch()
{
	chld++;
}

main()
{
	int me, a, b, st, fd[2], back[2];
	char ch;

	me = getpid();
	c("getpgrp", getpgrp(0) > 0 ? 0 : -1);
	c("getpgrp missing", getpgrp(29999));
	signal_(SIGCHLD, catch);
	pipe(fd);
	pipe(back);
	a = child(fd, back);
	b = child(fd, back);
	read(back[0], &ch, 1);
	read(back[0], &ch, 1);
	p("same group", (long)(getpgrp(a) == getpgrp(me)));
	c("setpgrp", setpgrp(a, a));
	c("setpgrp", setpgrp(b, a));
	c("setpgrp missing", setpgrp(29999, 1));
	p("group of a", (long)(getpgrp(a) == a));
	p("group of b", (long)(getpgrp(b) == a));
	c("killpg bad", killpg(a, 40));
	c("killpg nobody", killpg(29999, 0));
	c("killpg", killpg(a, SIGSTOP));
	p("stopped", (long)(wait4(a, &st, WUNTRACED, (struct rusage *)0) == a));
	p("status", (long)st);
	p("stopped", (long)(wait4(b, &st, WUNTRACED, (struct rusage *)0) == b));
	p("status", (long)st);
	c("reported once", wait4(a, &st, WUNTRACED|WNOHANG, (struct rusage *)0));
	p("SIGCHLD came", (long)(chld > 0));
	c("continue", kill(-a, SIGCONT));
	write(fd[1], "gg", 2);
	p("ends", (long)(wait4(-a, &st, 0, (struct rusage *)0) > 0));
	p("status", (long)st);
	p("ends", (long)(wait4(-a, &st, 0, (struct rusage *)0) > 0));
	p("status", (long)st);
	c("group is gone", killpg(a, 0));

	/* a stopped child ends by SIGKILL */
	a = child(fd, back);
	read(back[0], &ch, 1);
	kill(a, SIGTSTP);
	wait4(a, &st, WUNTRACED, (struct rusage *)0);
	p("tstp", (long)st);
	kill(a, SIGKILL);
	wait4(a, &st, 0, (struct rusage *)0);
	p("killed", (long)st);
	exit(0);
}

child(fd, back)
int *fd, *back;
{
	int pid;
	char ch;

	pid = fork();
	if (pid == 0) {
		write(back[1], "r", 1);
		while (read(fd[0], &ch, 1) != 1)
			;
		exit(2);
	}
	return (pid);
}
