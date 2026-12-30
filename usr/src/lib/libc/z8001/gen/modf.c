/*
 * modf(x, &i): i the integral part of x (towards zero), the result the fraction, both with the sign of x
 * (pdp/gen/modf.s).
 */

#include "ieee.h"

double
modf(x, ip)
double x, *ip;
{
	union ieee u, t;
	register int e, i, bits;

	u.d = x;
	e = (int)((u.s[0] >> 4) & EXPMASK) - 1023;
	if (e < 0) {
		t.d = 0.0;
		t.s[0] = u.s[0] & 0x8000;
		*ip = t.d;
		return (x);
	}
	if (e >= 52) {
		*ip = x;
		t.d = 0.0;
		t.s[0] = u.s[0] & 0x8000;
		return (t.d);
	}
	/* clear the 52 - e low bits of the mantissa */
	t.d = x;
	bits = 52 - e;
	for (i = 3; bits >= 16; i--) {
		t.s[i] = 0;
		bits -= 16;
	}
	if (bits)
		t.s[i] &= ~((1 << bits) - 1);
	*ip = t.d;
	if (t.d == x) {
		t.d = 0.0;
		t.s[0] = u.s[0] & 0x8000;
		return (t.d);
	}
	return (x - *ip);
}
