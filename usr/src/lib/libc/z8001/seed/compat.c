/*
 * What the programs built on the MUTOS seed libc need beyond it and the C
 * files of the 2.11BSD libc (tools/tc.py).  Temporary until plan M1.6.
 */
#include <stdio.h>
#include <stdarg.h>
#include <sys/file.h>
#include <stdlib.h>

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
	return (open(name, 2));
}
