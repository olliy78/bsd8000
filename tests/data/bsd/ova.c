#include <signal.h>

first(n)
{
	int v;

	v = second(n);			/* there and back */
	kill(getpid(), SIGUSR1);	/* handler() is in the other overlay */
	return (v + later(n));
}

later(n)
{
	return (n * 100);
}
