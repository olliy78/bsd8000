/* the user and group ids, groups, login name, priority, limits */
#include <sys/types.h>
#include <sys/time.h>
#include <sys/resource.h>

int gr[20];
struct rlimit rl;
char name[20];

main()
{
	int st, n;

	p("uid", (long)getuid());
	p("euid", (long)geteuid());
	p("gid", (long)getgid());
	p("egid", (long)getegid());
	c("setlogin", setlogin("tester"));
	c("getlogin", getlogin(name, sizeof name));
	s("login", name);
	c("setlogin long", setlogin("a_login_name_longer_than_sixteen"));
	c("getlogin efault", getlogin((char *)0x8000, 8));
	gr[0] = 5;
	gr[1] = 6;
	gr[2] = 7;
	c("setgroups", setgroups(3, gr));
	gr[0] = gr[1] = gr[2] = 0;
	n = getgroups(20, gr);
	p("getgroups", (long)n);
	p("groups", (long)(gr[0] * 100 + gr[1] * 10 + gr[2]));
	p("egid is the first", (long)getegid());
	c("getgroups small", getgroups(1, gr));
	c("setgroups many", setgroups(17, gr));
	c("setgid", setgid(3));
	p("gid", (long)getgid());
	p("egid", (long)getegid());
	c("setegid", setegid(4));
	p("egid", (long)getegid());

	p("priority", (long)getpriority(PRIO_PROCESS, 0));
	c("setpriority", setpriority(PRIO_PROCESS, 0, 5));
	p("priority", (long)getpriority(PRIO_PROCESS, 0));
	c("setpriority lower", setpriority(PRIO_PROCESS, 0, -5));
	p("priority", (long)getpriority(PRIO_PROCESS, 0));
	c("getpriority bad", getpriority(3, 0));
	c("getpriority nobody", getpriority(PRIO_PROCESS, 29999));

	c("getrlimit", getrlimit(RLIMIT_CORE, &rl));
	p("infinite", (long)(rl.rlim_cur == RLIM_INFINITY && rl.rlim_max == RLIM_INFINITY));
	rl.rlim_cur = 1000;
	rl.rlim_max = 2000;
	c("setrlimit", setrlimit(RLIMIT_CORE, &rl));
	rl.rlim_cur = rl.rlim_max = 0;
	getrlimit(RLIMIT_CORE, &rl);
	p("cur", rl.rlim_cur);
	p("max", rl.rlim_max);
	c("getrlimit bad", getrlimit(6, &rl));
	c("setrlimit efault", setrlimit(RLIMIT_CORE, (struct rlimit *)0x8000));

	/* everything a user may not do */
	fflush_();
	if (fork() == 0) {
		c("setuid", setuid(100));
		p("uid", (long)getuid());
		p("euid", (long)geteuid());
		c("setuid back", setuid(0));
		c("seteuid back", seteuid(0));
		c("setgid", setgid(0));
		c("setegid", setegid(0));
		c("setgroups", setgroups(1, gr));
		c("setlogin", setlogin("x"));
		c("raise the limit", setrlimit(RLIMIT_CORE, mk(3000L)));
		c("lower priority", setpriority(PRIO_PROCESS, 0, -10));
		c("chroot", chroot("/"));
		c("mknod", mknod("/tmp/n", 0100644, 0));
		c("kill root", kill(getppid(), 15));
		exit(0);
	}
	wait(&st);
	p("uid of the parent", (long)getuid());
	c("seteuid", seteuid(50));
	p("uid", (long)getuid());
	p("euid", (long)geteuid());
	c("seteuid", seteuid(0));
	p("euid", (long)geteuid());
	exit(0);
}

fflush_()
{
}

mk(v)
long v;
{
	rl.rlim_cur = rl.rlim_max = v;
	return ((int)&rl);
}
