#include "t.h"

extern	int caught, b_one();

a_one(i)
{
	return (i + 1);
}

a_fork()
{
	int st, n;

	if (fork() == 0) {
		n = b_one(10) + a_one(10);	/* 22 + 11 */
		exit(n);
	}
	st = status();
	return (st != (33 << 8) || a_one(1) != 2);
}

a_raise(i)
{
	int before = caught;

	kill(getpid(), SIGINT);
	/* back in this overlay */
	check("handler ran", caught == before + 1, (long)i);
	if (a_one(i) != i + 1)
		check("overlay after the handler", 0, (long)i);
}
