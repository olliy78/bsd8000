/* the terminal: sgttyb, tchars, ltchars, local modes, window size, process groups, job control, /dev/tty */
#include <sys/types.h>
#include <sys/time.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <signal.h>

struct sgttyb sg, save;
struct tchars tc;
struct ltchars lt;
struct winsize ws;
int winch;

onwinch()
{
	winch++;
}

main()
{
	int me, pid, st, fd, n, v, local;
	long there;
	char b[80];

	me = getpid();
	c("getp", ioctl(0, TIOCGETP, &sg));
	p("erase", (long)(sg.sg_erase & 0377));
	p("kill", (long)(sg.sg_kill & 0377));
	p("echo", (long)((sg.sg_flags & ECHO) != 0));
	p("crmod", (long)((sg.sg_flags & CRMOD) != 0));
	p("cbreak", (long)((sg.sg_flags & (CBREAK|RAW)) != 0));
	save = sg;
	c("getc", ioctl(0, TIOCGETC, &tc));
	p("intr", (long)tc.t_intrc);
	p("eof", (long)tc.t_eofc);
	c("gltc", ioctl(0, TIOCGLTC, &lt));
	p("susp", (long)lt.t_suspc);
	p("werase", (long)lt.t_werasc);
	c("lget", ioctl(0, TIOCLGET, &local));
	p("crtbs", (long)((local & LCRTBS) != 0));
	c("getd", ioctl(0, TIOCGETD, &v));
	p("line", (long)v);
	v = 2;
	c("setd", ioctl(0, TIOCSETD, &v));
	v = 9;
	c("setd bad", ioctl(0, TIOCSETD, &v));

	/* a line typed at the terminal */
	s("ready", "line");
	n = read(0, b, sizeof b);
	p("read", (long)n);
	b[n - 1] = 0;
	s("typed", b);

	/* one character without waiting for the end of the line */
	sg.sg_flags |= CBREAK;
	sg.sg_flags &= ~ECHO;
	c("setn", ioctl(0, TIOCSETN, &sg));
	ioctl(0, TIOCGETP, &sg);
	p("cbreak", (long)((sg.sg_flags & (CBREAK|ECHO)) == CBREAK));
	s("ready", "key");
	n = read(0, b, sizeof b);
	p("read", (long)n);
	b[n] = 0;
	s("typed", b);
	c("fionread", ioctl(0, FIONREAD, &there));
	p("there", there);
	c("setp", ioctl(0, TIOCSETP, &save));

	c("gwinsz", ioctl(0, TIOCGWINSZ, &ws));
	p("rows", (long)ws.ws_row);
	p("columns", (long)ws.ws_col);
	signal_(SIGWINCH, onwinch);
	ws.ws_row = 30;
	c("swinsz", ioctl(0, TIOCSWINSZ, &ws));
	p("signal", (long)winch);
	ioctl(0, TIOCSWINSZ, &ws);
	p("no change, no signal", (long)winch);

	c("gpgrp", ioctl(0, TIOCGPGRP, &v));
	p("our group", (long)(v == getpgrp(0)));
	c("getown", fcntl(0, F_GETOWN, 0) == v ? 0 : -1);
	c("unknown", ioctl(0, _IO('t', 99), 0));
	c("efault", ioctl(0, TIOCGETP, (char *)0x8000));
	c("closed", ioctl(19, TIOCGETP, &sg));

	/* a background process that reads is stopped; in the foreground it goes on */
	pid = fork();
	if (pid == 0) {
		setpgrp(0, getpid());
		n = read(0, b, sizeof b);
		p("child read", (long)n);
		exit(0);
	}
	wait4(pid, &st, WUNTRACED, (struct rusage *)0);
	p("stopped by SIGTTIN", (long)st);
	setpgrp(pid, pid);
	c("to the child", ioctl(0, TIOCSPGRP, &pid));
	/* we are in the background now */
	signal_(SIGTTOU, SIG_IGN);
	c("read in the background, ignored", stopped_read());
	s("ready", "child");
	kill(pid, SIGCONT);
	wait4(pid, &st, 0, (struct rusage *)0);
	p("status", (long)st);
	v = getpgrp(0);
	c("back", ioctl(0, TIOCSPGRP, &v));
	signal_(SIGTTOU, SIG_DFL);

	/* TOSTOP: a background process that writes is stopped */
	v = LTOSTOP;
	ioctl(0, TIOCLBIS, &v);
	pid = fork();
	if (pid == 0) {
		setpgrp(0, getpid());
		s("child", "writes");
		exit(0);
	}
	wait4(pid, &st, WUNTRACED, (struct rusage *)0);
	p("stopped by SIGTTOU", (long)st);
	ioctl(0, TIOCLBIC, &v);
	kill(pid, SIGCONT);
	wait4(pid, &st, 0, (struct rusage *)0);
	p("status", (long)st);

	fd = open("/dev/tty", O_RDWR, 0);
	c("open tty", fd < 0 ? -1 : 0);
	c("write tty", write(fd, "to the terminal\n", 16));
	if (fork() == 0) {
		c("notty", ioctl(fd, TIOCNOTTY, 0));
		c("open tty", open("/dev/tty", O_RDWR, 0));
		exit(0);
	}
	wait(&st);
	exit(0);
}

stopped_read()
{
	char b[1];

	signal_(SIGTTIN, SIG_IGN);
	return (read(0, b, 1));
}
