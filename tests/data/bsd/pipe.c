/* pipe, FIONREAD, FIONBIO, non-blocking I/O, SIGPIPE, select, pselect */
#include <sys/types.h>
#include <sys/file.h>
#include <sys/time.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <signal.h>

long lseek();
char b[8192];
int got;

catch(sig)
{
	got = sig;
}

main()
{
	int fd[2], n, st, pid;
	long rd, wr, cnt, mask;
	int on;
	struct timeval tv;

	c("pipe", pipe(fd));
	p("descriptors", (long)(fd[0] * 100 + fd[1]));
	c("write", write(fd[1], "hello", 5));
	c("fionread", ioctl(fd[0], FIONREAD, &cnt));
	p("there", cnt);
	c("read", read(fd[0], b, sizeof b));
	c("read of write end", read(fd[1], b, 1));
	r("lseek", lseek(fd[0], 0L, L_SET));

	tv.tv_sec = 0;
	tv.tv_usec = 20000;
	rd = 1L << fd[0];
	wr = 1L << fd[1];
	c("select", select(30, &rd, &wr, (long *)0, &tv));
	p("readable", rd);
	p("writable", wr);
	write(fd[1], "x", 1);
	rd = 1L << fd[0];
	c("select", select(30, &rd, (long *)0, (long *)0, (struct timeval *)0));
	p("readable", rd);
	read(fd[0], b, 1);
	rd = 1L << 20;
	c("select closed", select(30, &rd, (long *)0, (long *)0, &tv));
	tv.tv_usec = 2000000L;
	c("select bad time", select(0, (long *)0, (long *)0, (long *)0, &tv));

	on = 1;
	c("fionbio", ioctl(fd[0], FIONBIO, &on));
	c("read empty", read(fd[0], b, 1));
	c("getfl", fcntl(fd[0], F_GETFL, 0));
	c("setfl", fcntl(fd[0], F_SETFL, 0));
	c("getfl", fcntl(fd[0], F_GETFL, 0));
	c("ioctl of a pipe", ioctl(fd[0], TIOCGETP, b));
	c("fcntl setfl", fcntl(fd[1], F_SETFL, O_NONBLOCK));
	for (n = 0; n < 20 && write(fd[1], b, 1024) == 1024; n++)
		;
	p("full after some", (long)(n > 0 && n < 20));
	c("write full", write(fd[1], b, 1024));
	close(fd[0]);
	close(fd[1]);

	/* more than the pipe holds: the writer waits for the reader */
	pipe(fd);
	pid = fork();
	if (pid == 0) {
		close(fd[0]);
		for (n = 0; n < sizeof b; n++)
			b[n] = n % 251;
		c("long write", write(fd[1], b, sizeof b));
		exit(0);
	}
	close(fd[1]);
	for (cnt = 0, rd = 0; (n = read(fd[0], b, 1000)) > 0; cnt += n)
		for (on = 0; on < n; on++)
			rd += (b[on] & 0377) != (cnt + on) % 251;
	wait(&st);
	p("received", cnt);
	p("wrong", rd);
	p("end of file", (long)read(fd[0], b, 1));
	close(fd[0]);

	pipe(fd);
	close(fd[0]);
	signal_(SIGPIPE, catch);
	c("write without reader", write(fd[1], "x", 1));
	p("signal", (long)got);
	signal_(SIGPIPE, SIG_IGN);
	c("ignored", write(fd[1], "x", 1));
	close(fd[1]);
	c("pipe efault", pipe_bad());
	exit(0);
}

/* a descriptor table without room for two */
pipe_bad()
{
	int fd[2];

	while (dup(0) >= 0)
		;
	return (pipe(fd));
}
