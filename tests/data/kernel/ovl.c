/* overlays of a program: calls across them, fork inside one, a signal whose handler is in the other */
#include "t.h"

int	a_one(), a_fork(), b_one(), b_catch(), a_raise();
int	caught;

main()
{
	int i, st;
	long sum = 0;

	for (i = 0; i < 100; i++)
		sum += a_one(i) + b_one(i);
	check("calls", sum == 100L * 99 / 2 * 3 + 300, sum);
	check("fork in an overlay", a_fork() == 0, 0L);
	signal(SIGINT, b_catch);
	for (i = 0; i < 20; i++)
		a_raise(i);
	check("signals into the other overlay", caught == 20, (long)caught);
	exit(0);
}
