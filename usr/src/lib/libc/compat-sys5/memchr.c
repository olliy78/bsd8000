/*
 * Copyright (c) 1985 Regents of the University of California.
 * All rights reserved.  The Berkeley software License Agreement
 * specifies the terms and conditions for redistribution.
 */

/*
 * Sys5 compat routine
 */

#if defined(LIBC_SCCS) && !defined(lint)
static char sccsid[] = "@(#)memchr.c	5.2 (Berkeley) 86/03/09";
#endif

char *
memchr(s, c, n)
	register char *s;
	register c, n;
{
	while (--n >= 0)
#ifdef z8001
		/* PL500 never finds a byte of 0200 and more: char is signed */
		if ((*s++ & 0377) == (c & 0377))
#else
		if (*s++ == c)
#endif
			return (--s);
	return (0);
}
