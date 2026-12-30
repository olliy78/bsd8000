/*
 * BSD 8000: the machine dependent system calls, in the place of sys/pdp/kern_pdp.c.  lock() is that
 * of 2.11BSD; the calls of the PDP-11 that have no meaning here keep their numbers and answer as
 * m8krun does (doc/syscall.md).
 */

#include "param.h"
#include "../machine/reg.h"

#include "systm.h"
#include "user.h"
#include "proc.h"

/* where the user's registers are saved, for ptrace (sys_process.c): r0 to r14, sp, pc */
char regloc[] = {
	R0, R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, SP, PC
};

/*
 * lock user into core as much as possible.  swapping may still occur if core grows.
 */
lock()
{
	register struct a {
		int	flag;
	};

	if (!suser())
		return;
	if (((struct a *)u.u_ap)->flag)
		u.u_procp->p_flag |= SULOCK;
	else
		u.u_procp->p_flag &= ~SULOCK;
}

/* call a kernel address from user mode: not on this machine */
ucall()
{
	u.u_error = EPERM;
}

/* map physical memory into the process: memory is read through /dev/mem */
phys()
{
	u.u_error = EPERM;
}

/* a data read of the text: ptrace does it; the number stays */
fetchi()
{
	u.u_error = ENOSYS;
}

/* the floating point error registers: the code of the emulation is in u_code of the signal */
fperr()
{
	u.u_error = ENOSYS;
}

/* format E805 only */
nostk()
{
	u.u_error = EINVAL;
}
