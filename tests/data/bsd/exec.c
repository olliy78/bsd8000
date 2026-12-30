/* execve with arguments and environment, #!, close on exec, errors */
#include <sys/types.h>
#include <sys/file.h>
#include <fcntl.h>
#include <signal.h>

extern char **environ;
char *args[5], *envs[3], line[200];

catch()
{
}

main(argc, argv, envp)
char **argv, **envp;
{
	int i, st, fd;

	if (argc > 1 && same(argv[1], "show")) {
		p("argc", (long)argc);
		for (i = 1; i < argc; i++)
			s("arg", argv[i]);
		for (i = 0; envp[i]; i++)
			s("env", envp[i]);
		p("environ", (long)(environ == envp));
		c("closed", write(10, "", 0));
		c("kept", write(11, "", 0));
		p("caught is default", (long)signal_old(SIGHUP));
		p("ignored stays", (long)signal_old(SIGINT));
		exit(0);
	}
	if (argc > 2 && same(argv[1], "-x")) {
		/* the name of the interpreter, its argument, the script, the arguments */
		p("argc", (long)argc);
		for (i = 0; i < argc; i++)
			s("arg", argv[i]);
		exit(0);
	}
	chdir("/tmp");
	fd = open("plain", O_WRONLY|O_CREAT, 0666);
	write(fd, "not a program at all\n", 21);
	dup2(fd, 10);
	fcntl(10, F_SETFD, 1);
	dup2(fd, 11);
	close(fd);
	signal_(SIGHUP, catch);
	signal_(SIGINT, SIG_IGN);

	args[0] = "exec";
	args[1] = "show";
	args[2] = "two words";
	args[3] = "";
	envs[0] = "A=1";
	envs[1] = "B=";
	run(argv[0], args, envs);

	c("missing", execve("/nowhere", args, envs));
	c("not executable", execve("plain", args, envs));
	c("directory", execve("/tmp", args, envs));
	chmod("plain", 0755);
	c("no magic", execve("plain", args, envs));
	c("args efault", execve(argv[0], (char **)0x8000, envs));

	script("plain", "#!", argv[0], " -x\n");
	args[0] = "ignored";
	args[1] = "p1";
	args[2] = "p2";
	args[3] = 0;
	args[0] = "x";
	run_script("plain", args);
	script("plain", "#!", "/nowhere", "\n");
	c("no interpreter", execve("plain", args, envs));
	script("plain", "#!", "/tmp/plain", "\n");
	c("script as interpreter", execve("plain", args, envs));
	script("plain", "#!", "/tmp/an_interpreter_with_a_long_name_beyond_32", "\n");
	c("line too long", execve("plain", args, envs));
	unlink("plain");
	exit(0);
}

run(name, a, e)
char *name, **a, **e;
{
	int st;

	if (fork() == 0) {
		execve(name, a, e);
		c("execve", -1);
		exit(1);
	}
	wait(&st);
	p("status", (long)st);
}

/* the interpreter is this program under a short name: the line of #! has 32 characters */
run_script(name, a)
char *name, **a;
{
	run(name, a, envs);
}

script(name, a, b, c1)
char *name, *a, *b, *c1;
{
	int fd;

	fd = open(name, O_WRONLY|O_TRUNC, 0);
	write(fd, a, len(a));
	if (same(b, "/nowhere") || same(b, "/tmp/plain") || len(b) > 30)
		write(fd, b, len(b));
	else {
		unlink("i");
		link_or_copy(b, "i");
		write(fd, "i", 1);
	}
	write(fd, c1, len(c1));
	close(fd);
}

link_or_copy(from, to)
char *from, *to;
{
	int a, b, n;
	static char buf[1024];

	a = open(from, O_RDONLY, 0);
	b = open(to, O_WRONLY|O_CREAT|O_TRUNC, 0755);
	while ((n = read(a, buf, sizeof buf)) > 0)
		write(b, buf, n);
	close(a);
	close(b);
}

char *
tail(n)
register char *n;
{
	register char *t;

	for (t = n; *n; n++)
		if (*n == '/')
			t = n + 1;
	return (t);
}

signal_old(sig)
{
	int v[4];

	sigaction(sig, (int *)0, v);
	return (v[0]);
}
