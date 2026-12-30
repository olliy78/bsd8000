/*
 * BSD 8000: the clock, in the place of sys/pdp/clock.c.  The U880 sends a vectored interrupt with
 * the number of ticks (50 Hz) since the last one it sent (doc/mailbox.md): it counts them while the
 * level holds them back.  hardclock() is called once for each.
 */

#include "param.h"
#include "../machine/psl.h"
#include "../machine/reg.h"
#include "kernel.h"

static int clockon;		/* set by clkstart */

/* nothing to start: the U880 sends ticks from the moment the kernel runs; from here on they count */
clkstart()
{
	clockon = 1;
}

/* the interrupt: ar0 is the trap frame (machine/frame.h), n the number of ticks */
clkintr(ar0, n)
	register int *ar0;
	register int n;
{
	while (clockon && n-- > 0)
		hardclock(makedev(0, 0), (caddr_t)ar0[SP], ar0[R1], 0, 0, ar0[R0],
		    (caddr_t)ar0[PC], ar0[RPS]);
	cnpoll();
}

/*
 * The time of a clock chip, 0: none.  The clock of the U880 (class 6, doc/mailbox.md) is not read
 * yet; main() then takes the time of the root file system, as PL500 does on a PDP-11 without one.
 */
time_t
toyclk()
{
	return ((time_t)0);
}

/* the machine has no clock for profiling */
isprof()
{
	return (0);
}
