/*
 * x * 2^n (pdp/gen/ldexp.s): +-HUGE and ERANGE on overflow, 0 below the smallest number (the floating point
 * arithmetic has no denormals).
 */

#include <math.h>
#include <errno.h>
#include "ieee.h"

double
ldexp(x, n)
double x;
int n;
{
	union ieee u;
	register int e;

	u.d = x;
	e = (u.s[0] >> 4) & EXPMASK;
	if (e == 0)
		return (0.0);
	if (n > 4000)
		n = 4000;
	if (n < -4000)
		n = -4000;
	e += n;
	if (e <= 0)
		return (0.0);
	if (e >= EXPMASK) {
		errno = ERANGE;
		return (x < 0 ? -HUGE : HUGE);
	}
	u.s[0] = (u.s[0] & ~EXPBITS) | (e << 4);
	return (u.d);
}
