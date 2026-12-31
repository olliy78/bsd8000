/* TEST ONLY: /etc/init of the kernel tests.  Runs the programs of /etc/tests (one a line: name arguments), each
 * with its output in /out/name and /tmp as directory, writes "name status" to /out/status and to the console,
 * syncs and says "init: done".  System calls only, no library. */
#include <sys/types.h>

char	list[1024], path[64], out[64], *args[16];
int	status;

main()
{
	char *p, *name;
	int fd, n, pid, w, st;

	open("/dev/console", 2);
	dup(0);
	dup(0);
	say("init: start\n");
	fd = open("/etc/tests", 0);
	n = read(fd, list, sizeof(list) - 1);
	close(fd);
	list[n] = 0;
	status = creat("/out/status", 0666);
	for (p = list; *p; ) {
		n = 0;
		args[n++] = p;
		while (*p && *p != '\n') {
			if (*p == ' ') {
				*p++ = 0;
				if (*p && *p != '\n' && *p != ' ')
					args[n++] = p;
			} else
				p++;
		}
		if (*p)
			*p++ = 0;
		args[n] = 0;
		name = args[0];
		join(path, "/bin/", name);
		join(out, "/out/", name);
		args[0] = path;		/* a program may exec itself by argv[0] */
		pid = fork();
		if (pid == 0) {
			chdir("/tmp");
			close(status);		/* the program finds 0, 1 and 2 only */
			close(1);
			creat(out, 0666);
			close(2);
			dup(1);
			execv(path, args);
			say("init: exec failed\n");
			_exit(127);
		}
		if (pid < 0) {
			say("init: fork failed\n");
			continue;
		}
		while ((w = wait(&st)) != pid && w >= 0)
			;
		report(1, name, st);
		report(status, name, st);
		sync();
	}
	close(status);
	sync();
	say("init: done\n");
	for (;;)
		pause();
}

join(to, a, b)
register char *to, *a, *b;
{
	while (*to = *a++)
		to++;
	while (*to++ = *b++)
		;
}

say(s)
char *s;
{
	char *e;

	for (e = s; *e; e++)
		;
	write(1, s, e - s);
}

report(fd, name, st)
char *name;
{
	char b[80];
	register char *p;
	register int i;

	for (p = b; *p = *name; p++, name++)
		;
	*p++ = ' ';
	for (i = 12; i >= 0; i -= 4)
		*p++ = "0123456789abcdef"[(st >> i) & 15];
	*p++ = '\n';
	write(fd, b, p - b);
}
