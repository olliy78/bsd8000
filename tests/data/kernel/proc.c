/* fork, vfork, wait: each process has its own data and stack; pipes */
#include "t.h"

int	global = 100;
char	big[20000];

main()
{
	int i, pid, st, p[2], n, local;
	char b[64];
	static char buf[5000];

	local = 7;
	fill(big, sizeof big, 1);
	pid = fork();
	if (pid == 0) {
		check("child sees data", wrong(big, sizeof big, 1) == 0 && global == 100 && local == 7, 0L);
		fill(big, sizeof big, 2);
		global = 200;
		local = 8;
		exit(3);
	}
	check("fork", pid > 0, (long)errno);
	st = status();
	check("child status", st == (3 << 8), (long)st);
	check("parent data untouched", wrong(big, sizeof big, 1) == 0 && global == 100 && local == 7, 0L);

	if ((pid = vfork()) == 0) {
		global = 300;
		_exit(4);
	}
	st = status();
	check("vfork shares data", global == 300 && st == (4 << 8), (long)global);

	/* more through a pipe than the pipe holds */
	pipe(p);
	if (fork() == 0) {
		close(p[0]);
		for (i = 0; i < 6; i++) {
			fill(buf, sizeof buf, i);
			write(p[1], buf, sizeof buf);
		}
		exit(0);
	}
	close(p[1]);
	{
		long total = 0, bad = 0;
		while ((n = read(p[0], buf, 1234)) > 0)
			for (i = 0; i < n; i++, total++)
				if (buf[i] != (char)((int)(buf + total % sizeof buf) + total / sizeof buf))
					bad++;
		check("pipe", total == 30000L && bad == 0, total * 1000 + bad);
	}
	status();
	check("no more children", wait(&st) == -1 && errno == ECHILD, (long)errno);
	exit(0);
}
