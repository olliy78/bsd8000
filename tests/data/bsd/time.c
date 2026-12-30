/* gettimeofday, settimeofday, adjtime, the interval timers */
#include <sys/types.h>
#include <sys/time.h>
#include <signal.h>

struct timeval tv, tv2;
struct timezone tz;
struct itimerval it, old;
int alarms, virt, prof;

onalrm() { alarms++; }
onvt() { virt++; }
onprof() { prof++; }

main()
{
	long i, m;

	c("gettimeofday", gettimeofday(&tv, &tz));
	p("after 1987", (long)(tv.tv_sec > 536000000L));
	p("microseconds", (long)(tv.tv_usec >= 0 && tv.tv_usec < 1000000L));
	c("gettimeofday nothing", gettimeofday((struct timeval *)0, (struct timezone *)0));
	c("gettimeofday efault", gettimeofday((struct timeval *)0x8000, (struct timezone *)0));
	c("settimeofday efault", settimeofday((struct timeval *)0x8000, (struct timezone *)0) == -1 ? 0 : -1);

	signal_(SIGALRM, onalrm);
	it.it_value.tv_sec = 100;
	it.it_interval.tv_sec = 5;
	c("setitimer", setitimer(ITIMER_REAL, &it, &old));
	p("was off", (long)(old.it_value.tv_sec == 0));
	c("getitimer", getitimer(ITIMER_REAL, &old));
	p("value", (long)(old.it_value.tv_sec >= 99 && old.it_value.tv_sec <= 100));
	p("interval", old.it_interval.tv_sec);
	it.it_value.tv_sec = 1;
	it.it_interval.tv_sec = 1;
	setitimer(ITIMER_REAL, &it, (struct itimerval *)0);
	m = 0;
	while (alarms < 2)
		sigsuspend(&m);
	p("repeats", (long)(alarms >= 2));
	it.it_value.tv_sec = 0;
	it.it_interval.tv_sec = 0;
	setitimer(ITIMER_REAL, &it, (struct itimerval *)0);
	c("setitimer bad", setitimer(3, &it, &old));
	c("getitimer bad", getitimer(3, &old));
	c("setitimer efault", setitimer(ITIMER_REAL, (struct itimerval *)0x8000, &old));

	signal_(SIGVTALRM, onvt);
	signal_(SIGPROF, onprof);
	it.it_value.tv_usec = 100000L;
	c("virtual", setitimer(ITIMER_VIRTUAL, &it, (struct itimerval *)0));
	c("prof", setitimer(ITIMER_PROF, &it, (struct itimerval *)0));
	for (i = 0; i < 3000000L && !(virt && prof); i++)
		;
	p("virtual came", (long)virt);
	p("prof came", (long)prof);
	exit(0);
}
