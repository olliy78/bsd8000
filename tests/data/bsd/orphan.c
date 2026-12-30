/* processes that would stay for ever: they end with m8krun */
#include <signal.h>
#include <sys/types.h>

main()
{
	long m;
	int i;

	m = 0;
	for (i = 0; i < 3; i++)
		if (fork() == 0) {
			signal_(SIGHUP, SIG_IGN);
			signal_(SIGTERM, SIG_IGN);
			if (i == 0)
				kill(getpid(), SIGSTOP);
			for (;;)
				sigsuspend(&m);
		}
	s("ready", "now");
	for (;;)
		sigsuspend(&m);
}
