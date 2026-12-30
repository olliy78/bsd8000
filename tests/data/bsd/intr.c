/* a signal during a blocking call: with SA_RESTART the call goes on, without it ends with EINTR */
#include <sys/types.h>
#include <sys/time.h>
#include <sys/resource.h>
#include <signal.h>
#include <errno.h>

int fd[2], caught, to_child, drain_to;
int release(), drain();
struct sigaction sa;
struct itimerval it;

handler()
{
	caught++;
	write(fd[1], "h", 1);
}

set(flags)
{
	sa.sa_handler = handler;
	sa.sa_mask = 0;
	sa.sa_flags = flags;
	sigaction(SIGALRM, &sa, (struct sigaction *)0);
}

/* SIGALRM after a second, while the caller sleeps */
timer()
{
	it.it_value.tv_sec = 1;
	it.it_value.tv_usec = 0;
	it.it_interval.tv_sec = 0;
	it.it_interval.tv_usec = 0;
	setitimer(ITIMER_REAL, &it, (struct itimerval *)0);
}

main()
{
	char b[4];
	int n, st, pid, to[2];
	long rd, m;

	pipe(fd);
	set(SA_RESTART);
	timer();
	n = read(fd[0], b, sizeof b);
	c("read restarted", n);
	p("handler ran", (long)caught);

	set(0);
	timer();
	c("read interrupted", read(fd[0], b, sizeof b));
	p("handler ran", (long)caught);
	read(fd[0], b, 1);

	/* select and sigsuspend are never restarted */
	set(SA_RESTART);
	pipe(to);
	timer();
	rd = 1L << to[0];
	c("select", select(30, &rd, (long *)0, (long *)0, (struct timeval *)0));
	read(fd[0], b, 1);
	timer();
	m = 0;
	c("sigsuspend", sigsuspend(&m));
	read(fd[0], b, 1);

	/* wait4: restarted, the child ends later */
	pid = fork();
	if (pid == 0) {
		signal_(SIGALRM, SIG_DFL);
		close(to[1]);
		read(to[0], b, 1);	/* until the parent has seen its signal */
		exit(4);
	}
	set(0);
	timer();
	c("wait interrupted", wait4(pid, &st, 0, (struct rusage *)0));
	read(fd[0], b, 1);
	set(SA_RESTART);
	sa.sa_handler = release;
	to_child = to[1];
	sigaction(SIGALRM, &sa, (struct sigaction *)0);
	timer();
	p("wait restarted", (long)(wait4(pid, &st, 0, (struct rusage *)0) == pid));
	p("status", (long)(st >> 8));
	p("handler ran", (long)caught);

	/* write into a full pipe */
	write_full(SA_RESTART);
	write_full(0);
	exit(0);
}

release()
{
	caught++;
	write(to_child, "g", 1);
}

drain()
{
	static char b[4096];	/* all of it: a writer waits until the pipe is empty */

	caught++;
	read(drain_to, b, sizeof b);
}

write_full(flags)
{
	static char b[1024];
	int f[2], n;

	pipe(f);
	drain_to = f[0];
	sa.sa_handler = drain;
	sa.sa_mask = 0;
	sa.sa_flags = flags;
	sigaction(SIGALRM, &sa, (struct sigaction *)0);
	for (n = 0; n < 4; n++)
		write(f[1], b, sizeof b);
	timer();
	c(flags ? "write restarted" : "write not restarted", write(f[1], b, sizeof b));
	close(f[0]);
	close(f[1]);
}
