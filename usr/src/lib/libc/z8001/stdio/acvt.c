/*
 * __acvt(d, nd, buf, &sign): a floating point number in hexadecimal for %a (stdio/acvt.c for the IEEE doubles of the
 * Z8001).  The form is that of C99: 0x1.<13 hex digits>p<binary exponent>; nd < 0: only the significant digits.  A
 * given precision cuts without rounding, as stdio/acvt.c does.
 */

#include <stdio.h>

#include "local.h"

union U {
	double d;
	unsigned s[4];
};

extern char _hextab[];

char *
__acvt(double d, int nd, char *buf, int *sign)
{
	union U U;
	register char *b = buf;
	register int i, s;
	int e, n;

	U.d = d;
	*sign = U.s[0] & 0x8000;
	e = (U.s[0] >> 4) & 0x7ff;
	*b++ = '0';
	*b++ = 'X';
	*b++ = e ? '1' : '0';
	*b++ = '.';
	*b++ = _hextab[U.s[0] & 15];
	for (i = 1; i < 4; i++)
		for (s = 12; s >= 0; s -= 4)
			*b++ = _hextab[(U.s[i] >> s) & 15];
	if (e == 0)
		b = buf + 4;		/* zero */
	if (nd >= 0) {
		n = b - (buf + 4);
		while (n > nd)
			b--, n--;
		while (n++ < nd)
			*b++ = '0';
		if (nd == 0)
			b = buf + 3;
	} else {
		while (b > buf + 4 && b[-1] == '0')
			b--;
		if (b == buf + 4)
			b--;		/* drop the point too */
	}
	*b++ = 'P';
	s = e ? e - 1023 : 0;
	if (s < 0) {
		*b++ = '-';
		s = -s;
	} else
		*b++ = '+';
	if (s >= 1000)
		*b++ = _hextab[s / 1000];
	if (s >= 100)
		*b++ = _hextab[s / 100 % 10];
	if (s >= 10)
		*b++ = _hextab[s / 10 % 10];
	*b++ = _hextab[s % 10];
	*b = 0;
	return buf;
}
