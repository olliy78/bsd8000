/* shared by the programs of tests/test_kernel_memory*.py */
#include <stdio.h>
#include <sys/types.h>
#include <signal.h>
#include <errno.h>

extern	int errno;
char	*sbrk();

/* one line per check, "ok name" or "FAIL name value"; unbuffered, the children share the file */
check(name, ok, value)
	char *name;
	long value;
{
	char b[80];

	if (ok)
		sprintf(b, "ok %s\n", name);
	else
		sprintf(b, "FAIL %s %ld\n", name, value);
	write(1, b, strlen(b));
}

/* the status of one child: exit code << 8 | signal */
status()
{
	int st;

	if (wait(&st) < 0)
		return (-1);
	return (st);
}

/* fill and verify with a pattern that depends on the place and the seed */
fill(p, n, seed)
	register char *p;
	register unsigned n;
{
	while (n--) {
		*p = (int)p + seed;
		p++;
	}
}

long
wrong(p, n, seed)
	register char *p;
	register unsigned n;
{
	long w = 0;

	while (n--) {
		if (*p != (char)((int)p + seed))
			w++;
		p++;
	}
	return (w);
}

long
notzero(p, n)
	register char *p;
	register unsigned n;
{
	long w = 0;

	while (n--)
		if (*p++)
			w++;
	return (w);
}
