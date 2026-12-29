#include <sys/types.h>
#ifndef _Z8_TIME
#define _Z8_TIME
struct	tm {		/* as in <time.h> of V7 */
	int	tm_sec;
	int	tm_min;
	int	tm_hour;
	int	tm_mday;
	int	tm_mon;
	int	tm_year;
	int	tm_wday;
	int	tm_yday;
	int	tm_isdst;
};
#endif
long	time();
char	*ctime();
struct tm *localtime();
