/* localtime, gmtime, ctime, asctime and strftime (PL500 has no mktime) (plan M1.6); the host builds the same file. */
#include <stdio.h>
#include <time.h>
#ifdef HOSTTEST
#include <stdlib.h>
typedef long tm_t;		/* time_t of the host is 64 bits: the values here fit 32 */
#else
#include <sys/types.h>
typedef long tm_t;
#endif

long	seed = 3;

long
rnd()
{
	seed = (seed * 1103515245L + 12345L) & 0x7fffffffL;
	return (seed);
}

int
main()
{
	long i, k;
	time_t t;
	struct tm *p, copy;
	char b[300];

	for (i = 0; i < 500; i++) {
		t = i < 20 ? (i - 10) * 86400L * 365 : i < 450 ? rnd() % 2000000000L : (i - 450) * 3600L + 1761440000L;
		p = gmtime(&t);
		printf("g %ld %d %d %d %d %d %d %d %d %d %s", (long)t, p->tm_year, p->tm_mon, p->tm_mday, p->tm_hour,
		    p->tm_min, p->tm_sec, p->tm_wday, p->tm_yday, p->tm_isdst, asctime(p));
		p = localtime(&t);
		printf("l %d %d %d %d %d %d %d %s", p->tm_year, p->tm_mon, p->tm_mday, p->tm_hour, p->tm_min, p->tm_isdst,
		    p->tm_yday, ctime(&t));
		copy = *p;
		strftime(b, sizeof b, "%a %A %b %B %d %H %I %j %m %M %p %S %y %Y %% %x %X %Z %U %W %w", &copy);
		printf("f %s\n", b);
	}
	printf("end\n");
	return (0);
}
