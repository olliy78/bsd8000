/*
 * BSD 8000: what stays of sys/pdp/clock.c.  The clock is a message of the U880, so there is nothing
 * to start here; clkstart is one of the stubs (M3.3).
 */

#include "param.h"

/* the machine has no clock for profiling */
isprof()
{
	return (0);
}
