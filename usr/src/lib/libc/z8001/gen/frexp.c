/*
 * x = frexp(x, &e) * 2^e with 0.5 <= |result| < 1 (pdp/gen/frexp.s); 0 gives 0 and e = 0.
 */

#include "ieee.h"

double
frexp(x, ip)
double x;
int *ip;
{
	union ieee u;
	register int e;

	u.d = x;
	e = (u.s[0] >> 4) & EXPMASK;
	if (e == 0) {
		*ip = 0;
		return (0.0);
	}
	*ip = e - BIAS;
	u.s[0] = (u.s[0] & ~EXPBITS) | (BIAS << 4);
	return (u.d);
}
