/*
 * What cpp needs beyond the MUTOS seed libc and the C files of the 2.11BSD libc
 * it is linked with (tools/tc.py, build_cpp).  Temporary until plan M1.6.
 */
#include <stdio.h>
#include <stdarg.h>
#include <sys/file.h>
#include <stdlib.h>

char	*__progname = "cpp";		/* used by getopt.c */

/* The V7 printf family ends in _doprnt(), which takes the argument list. */
vfprintf(fp, fmt, ap)
	FILE *fp;
	char *fmt;
	va_list ap;
{
	_doprnt(fmt, ap, fp);
	return (ferror(fp) ? EOF : 0);
}

/* V7 open() cannot create: create exclusively enough for one process. */
mkstemp(name)
	char *name;
{
	int fd;

	mktemp(name);
	if ((fd = creat(name, 0600)) < 0)
		return (-1);
	close(fd);
	return (open(name, O_RDWR));
}
