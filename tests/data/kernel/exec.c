/* exec of every program format, with arguments; errors */
#include "t.h"

char	*formats[] = { "/bin/args407", "/bin/args410", "/bin/args411", "/bin/args430", "/bin/args431", 0 };
char	longarg[900];
char	*env[] = { "E=1", 0 };

main()
{
	int i, st;
	char *a[4];

	for (i = 0; i < sizeof longarg - 1; i++)
		longarg[i] = 'a' + i % 26;
	for (i = 0; formats[i]; i++) {
		if (fork() == 0) {
			a[0] = "x";
			a[1] = "one";
			a[2] = "two words";
			a[3] = 0;
			execve(formats[i], a, env);
			exit(99);
		}
		st = status();
		check(formats[i], st == (3 << 8), (long)st);
		if (vfork() == 0) {
			execle(formats[i], "x", longarg, (char *)0, env);
			_exit(99);
		}
		st = status();
		check("long argument", st == (2 << 8), (long)st);
	}
	check("no such file", execl("/bin/nothing", "x", (char *)0) == -1 && errno == ENOENT, (long)errno);
	a[0] = "x";
	a[1] = 0;
	i = creat("junk", 0755);
	write(i, "not a program at all, but longer than a header\n", 47);
	close(i);
	i = execve("junk", a, env);
	check("not a program", i == -1 && errno == ENOEXEC, (long)errno);
	i = execve((char *)0xc000, a, env);
	check("bad path", i == -1 && errno == EFAULT, (long)errno);
	exit(0);
}
