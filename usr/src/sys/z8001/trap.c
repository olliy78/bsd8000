/*
 * BSD 8000: of sys/pdp/trap.c only nosys() is here yet; trap() and syscall() are stubs (M3.3).
 */

#include "param.h"
#include "user.h"
#include "proc.h"
#include "errno.h"
#include "signalvar.h"

/*
 * nonexistent system call-- signal process (may want to handle it)
 * flag error if process won't see signal immediately
 */
nosys()
{
	if (u.u_signal[SIGSYS] == SIG_IGN || u.u_signal[SIGSYS] == SIG_HOLD)
		u.u_error = EINVAL;
	psignal(u.u_procp, SIGSYS);
}
