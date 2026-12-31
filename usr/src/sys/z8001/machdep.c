/*
 * BSD 8000: the parts of sys/pdp/machdep.c that the Z8001 has: registers at exec, signal delivery
 * and return (doc/syscall.md, section 3).  Also addupc and the floating point registers, which the
 * PDP-11 has in assembler.
 */

#include "param.h"
#include "../machine/psl.h"
#include "../machine/reg.h"
#include "../machine/seg.h"

#include "signalvar.h"
#include "user.h"
#include "proc.h"
#include "systm.h"

#define	USERPCSEG	0x0100		/* PC segment word of segment 1 */

/*
 * The registers of a new program: r0 to r7 are 0, no condition bits, the entry point.  The stack
 * pointer is set by the caller.
 */
setregs(entry)
	u_int entry;
{
	register int i;

	for (i = R0; i <= R7; i++)
		u.u_ar0[i] = 0;
	u.u_ar0[RPS] &= ~PSL_ALLCC;
	u.u_ar0[PCSEG] = USERPCSEG;
	u.u_ar0[PC] = entry & ~01;
	u.u_fps.u_fpsr = 0;
}

/*
 * Send a signal: the frame on the stack of the user is the signal number, the code, a pointer to
 * the context and struct sigcontext.  The trampoline at pcb_sigc starts, the handler is in r1.
 */
sendsig(p, sig, mask)
	int (*p)(), sig;
	long mask;
{
	struct sigframe {
		int	sf_signum;
		int	sf_code;
		struct	sigcontext *sf_scp;
		struct	sigcontext sf_sc;
	};
	struct sigframe sf;
	register struct sigframe *sfp = &sf;
	register struct sigcontext *scp = &sf.sf_sc;
	register int *regs;
	register int i;
	int oonstack;
	caddr_t n;

	regs = u.u_ar0;
	oonstack = u.u_sigstk.ss_flags & SA_ONSTACK;
	if	((u.u_psflags & SAS_ALTSTACK) &&
		 !(u.u_sigstk.ss_flags & SA_ONSTACK) &&
		 (u.u_sigonstack & sigmask(sig)))
		{
		n = u.u_sigstk.ss_base + u.u_sigstk.ss_size - sizeof (sf);
		u.u_sigstk.ss_flags |= SA_ONSTACK;
		}
	else
		n = (caddr_t)regs[SP] - sizeof (sf);
	if	(!(u.u_sigstk.ss_flags & SA_ONSTACK) &&
		 n < (caddr_t)-ctob(u.u_ssize) &&
		 !grow(n))
		{
		/*
		 * Process has trashed its stack; give it an illegal
		 * instruction violation to halt it in its tracks.
		 */
		fatalsig(SIGILL);
		return;
		}
	sfp->sf_signum = sig;
	if (sig == SIGILL || sig == SIGFPE) {
		sfp->sf_code = u.u_code;
		u.u_code = 0;
	} else
		sfp->sf_code = 0;
	sfp->sf_scp = (struct sigcontext *)
			(n + (u_int)&((struct sigframe *)0)->sf_sc);
	scp->sc_onstack = oonstack;
	scp->sc_mask = mask;
	scp->sc_sp = regs[SP];
	scp->sc_fp = regs[R14];
	for (i = 0; i < 8; i++)
		scp->sc_r[i] = regs[R0 + i];
	scp->sc_pc = regs[PC];
	scp->sc_ps = regs[RPS];
	scp->sc_ovno = u.u_ovdata.uo_ovbase ? u.u_ovdata.uo_curov : 0;
	copyout((caddr_t)sfp, n, sizeof(*sfp));
	regs[R1] = (int)p;
	regs[SP] = (int)n;
	regs[PC] = (int)u.u_pcb.pcb_sigc;
}

/*
 * Return from a signal handler.  Of the FCW of the context only the condition bits are taken;
 * a context with other bits changed, or with an overlay the program does not have: EINVAL.
 */
sigreturn()
{
	struct a {
		struct sigcontext *scp;
	};
	struct sigcontext sc;
	register struct sigcontext *scp = &sc;
	register int *regs = u.u_ar0;
	register int i;

	u.u_error = copyin((caddr_t)((struct a *)u.u_ap)->scp, (caddr_t)scp, sizeof(*scp));
	if (u.u_error)
		return;
	if (((scp->sc_ps ^ regs[RPS]) & ~PSL_ALLCC) != 0 ||
	    (scp->sc_ovno != 0 && u.u_ovdata.uo_ovbase == 0) ||
	    (u_int)scp->sc_ovno > NOVL || (scp->sc_ovno != 0 &&
	    u.u_ovdata.uo_ov_offst[scp->sc_ovno] ==
	    u.u_ovdata.uo_ov_offst[scp->sc_ovno - 1])) {	/* as emt() */
		u.u_error = EINVAL;
		return;
	}
	u.u_error = EJUSTRETURN;
	if	(scp->sc_onstack & SA_ONSTACK)
		u.u_sigstk.ss_flags |= SA_ONSTACK;
	else
		u.u_sigstk.ss_flags &= ~SA_ONSTACK;
	u.u_procp->p_sigmask = scp->sc_mask & ~sigcantmask;
	regs[SP] = scp->sc_sp;
	regs[R14] = scp->sc_fp;
	for (i = 0; i < 8; i++)
		regs[R0 + i] = scp->sc_r[i];
	regs[PC] = scp->sc_pc;
	regs[RPS] = scp->sc_ps;
	if (u.u_ovdata.uo_ovbase && scp->sc_ovno != u.u_ovdata.uo_curov) {
		u.u_ovdata.uo_curov = scp->sc_ovno;
		choverlay(RO);
	}
}

/*
 * A profiling tick: the counter of the place pc in the buffer of the user (PL500 mch_xxx.s).  A
 * bad buffer turns profiling off.
 */
addupc(pc, pbuf, ticks)
	caddr_t pc;
	register struct uprof *pbuf;
	int ticks;
{
	register u_int n;
	caddr_t a;
	int w;

	n = (u_int)pc - pbuf->pr_off;
	n = (u_int)(((u_long)(n >> 1) * (pbuf->pr_scale >> 1)) >> 14);
	n = (n + 1) & ~1;
	if (n >= pbuf->pr_size)
		return;
	a = (caddr_t)pbuf->pr_base + n;
	w = fuword(a);
	if (suword(a, w + ticks) < 0)
		pbuf->pr_scale = 0;
}

/* no floating point unit: there are no registers to save, restore or read */
/*ARGSUSED*/
savfp(fps)
	caddr_t fps;
{
}

/*ARGSUSED*/
restfp(fps)
	caddr_t fps;
{
}

/*ARGSUSED*/
stst(errp)
	caddr_t errp;
{
}
