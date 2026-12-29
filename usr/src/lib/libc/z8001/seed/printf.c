/*
 * printf() and fprintf() of the MUTOS seed libc do not know "*" for width and
 * precision, which ld and ar use.  These put the numbers into the format and
 * leave the rest to _doprnt() of the seed.  Temporary until plan M1.6.
 */
#include <stdio.h>

#define	NFMT	256
#define	NARGS	24

static
expand(fp, fmt, ap)
	FILE *fp;
	register char *fmt;
	register int *ap;
{
	char f[NFMT];
	int args[NARGS];
	register char *p;
	int n, islong;

	p = f;
	n = 0;
	while (*fmt && p < f + NFMT - 16 && n < NARGS - 1) {
		if ((*p++ = *fmt++) != '%')
			continue;
		if (*fmt == '%') {
			*p++ = *fmt++;
			continue;
		}
		islong = 0;
		while (*fmt == '-' || *fmt == '.' || *fmt >= '0' && *fmt <= '9'
		    || *fmt == '*' || *fmt == 'l') {
			if (*fmt == '*') {
				sprintf(p, "%d", *ap++);
				p += strlen(p);
				fmt++;
				continue;
			}
			if (*fmt == 'l')
				islong = 1;
			*p++ = *fmt++;
		}
		if (*fmt == 'D' || *fmt == 'O' || *fmt == 'X' || *fmt == 'U')
			islong = 1;
		if (*fmt == 0)
			break;
		*p++ = *fmt++;
		args[n++] = *ap++;
		if (islong)
			args[n++] = *ap++;
	}
	*p = 0;
	_doprnt(f, args, fp);
}

printf(fmt, args)
	char *fmt;
	int args;
{
	expand(stdout, fmt, &args);
	return (ferror(stdout) ? EOF : 0);
}

fprintf(fp, fmt, args)
	FILE *fp;
	char *fmt;
	int args;
{
	expand(fp, fmt, &args);
	return (ferror(fp) ? EOF : 0);
}
