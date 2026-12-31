/*
 * BSD 8000: traps and system calls, in the place of sys/pdp/trap.c, and the dispatcher of the
 * common entry (mch_trap.s).  The order of actions is that of PL500; the frame is struct trapframe
 * (machine/frame.h) with u.u_ar0 at r0.  All of this file is in the base.
 */

#include "param.h"
#include <machine/memmap.h>
#include "../machine/psl.h"
#include "../machine/reg.h"
#include "../machine/seg.h"
#include "../machine/koverlay.h"
#include "../machine/mbx.h"

#include "signalvar.h"
#include "systm.h"
#include "user.h"
#include "proc.h"
#include "kernel.h"
#include "errno.h"

#define	SC_OVERLAY	255		/* sc #255: overlay switch of the user */

#define	STKPATTERN	0xA5A5
#define	STKWORDS	4

/* the fields of the fault word of the mapper (doc/design.md, section 4) */
#define	FLT_WARN	0x2000		/* the page is a warning page */
/* bits 11 and 12 are those of the page: valid and writable; bit 9 of the access: read */
#define	FLT_REFUSED(f)	(((f) & 0x0800) == 0 || (((f) & 0x0200) == 0 && ((f) & 0x1000) == 0))
/* a trap of an access that was done: to the warning page */
#define	FLT_WARNONLY(f)	(((f) & FLT_WARN) && !FLT_REFUSED(f))

/*
 * Both stacks of the u page are checked at the end of each trap and in swtch(): the return stack of
 * the overlays by its pointer, the kernel stack by a pattern in its lowest words.
 */
stkcheck()
{
	register u_short *p;
	register int i;

	if ((u_short)u.u_kovsp < MM_KRETSTACK ||
	    (u_short)u.u_kovsp > MM_KRETSTACK + MM_KRETENTRIES * MM_KRETENTRY)
		panic("return stack of the overlays");
	p = (u_short *)MM_KSTACK;
	for (i = 0; i < STKWORDS; i++)
		if (p[i] != STKPATTERN)
			panic("kernel stack overflow");
}

/* the registers of a trap frame, for panics */
dumpframe(ar0)
	register int *ar0;
{
	register int i;

	for (i = 0; i < 15; i++)
		printf("r%d %x%s", i, ar0[i], i % 8 == 7 ? "\n" : " ");
	printf("sp %x\nid %x fcw %x pc %x:%x\n", ar0[SP], ar0[IDENT_], ar0[RPS],
	    ar0[PCSEG], ar0[PC]);
}

/*
 * The common entry of all traps and interrupts.  A trap leaves the level of the interrupted
 * program; only a program at level 0 gets it back here.
 */
trapc(ar0, kind)
	register int *ar0;
	int kind;
{
	int fault = 0;

	if (kind == K_VI) {
		intr(ar0);
		return;
	}
	if (kind == K_SEGT)
		fault = mapfault();	/* before interrupts: a later fault overwrites it */
	if (USERMODE(ar0[RPS]) || BASEPRI(ar0[RPS]))
		(void) _spl0();
	if (kind == K_SC) {
		if (!USERMODE(ar0[RPS]))
			trap(ar0, kind, fault);
		else if ((ar0[IDENT_] & 0xff) == SC_OVERLAY)
			emt(ar0);
		else
			syscall(ar0);
	} else
		trap(ar0, kind, fault);
	stkcheck();
	/*
	 * As the end of `call' in PL500: with interrupts off, look once more
	 * whether an interrupt on the way out wants the processor.
	 */
	if (USERMODE(ar0[RPS])) {
		while (_splhigh(), runrun) {
			(void) _spl0();
			u.u_fpsaved = 0;
			u.u_ar0 = ar0;
			userret(ar0, u.u_ru.ru_stime);
		}
		setlevel0();
	}
}

/*
 * Called for a trap that is not a system call of a user.
 */
trap(ar0, kind, fault)
	register int *ar0;
	int kind, fault;
{
	static int once_thru = 0;
	register int i;
	register struct proc *p;
	time_t syst;
	int user;
	mapinfo kernelmap;

	if (once_thru) {
		(void) _splhigh();
		for (;;)
			;
	}
	user = USERMODE(ar0[RPS]);
	/*
	 * An access of the kernel to the warning page of a stack is done; the
	 * stack grows when the program itself comes there.
	 */
	if (kind == K_SEGT && !user && FLT_WARNONLY(fault))
		return;
	if (kind == K_SEGT && !user && u.u_nofault) {
		ar0[PC] = (int)u.u_nofault;
		return;
	}
	if (!user) {
		once_thru = 1;
		(void) _splhigh();
		if (kind == K_SEGT)
			printf("fault %x\n", fault);
		printf("trap type %d\n", kind);
		dumpframe(ar0);
		panic("trap");
		/*NOTREACHED*/
	}
	savemap(kernelmap);
	syst = u.u_ru.ru_stime;
	p = u.u_procp;
	u.u_fpsaved = 0;
	u.u_ar0 = ar0;
	switch (kind) {

	case K_EPU:
		i = fptrap();
		u.u_code = ILL_RESAD_FAULT;
		break;

	case K_PRIV:
		i = SIGILL;
		u.u_code = ILL_RESAD_FAULT;
		break;

	case K_SEGT:
		/*
		 * The warning page is the lowest of the stack: the access is done; put a
		 * page below it.  At the limit the program goes on until it leaves the stack.
		 */
		if (FLT_WARNONLY(fault)) {
			if (!(u.u_sigstk.ss_flags & SA_ONSTACK))
				(void) grow(MIN((u_int)ar0[SP],
				    (u_int)-ctob(u.u_ssize)));
			goto out;
		}
		i = SIGSEGV;
		break;

	default:
		once_thru = 1;
		printf("trap type %d\n", kind);
		dumpframe(ar0);
		panic("trap");
		/*NOTREACHED*/
	}
	psignal(p, i);
out:
	userret(ar0, syst);
	restormap(kernelmap);
}

/*
 * The way back to a user program: signals, the scheduler, profiling.
 */
userret(ar0, syst)
	int *ar0;
	time_t syst;
{
	register int i;
	register struct proc *p = u.u_procp;

	while (i = CURSIG(p))
		postsig(i);
	curpri = setpri(p);
	if (runrun) {
		setrq(u.u_procp);
		u.u_ru.ru_nivcsw++;
		swtch();
	}
	if (u.u_prof.pr_scale)
		addupc((caddr_t)ar0[PC], &u.u_prof, (int)(u.u_ru.ru_stime - syst));
	if (u.u_fpsaved)
		restfp(&u.u_fps);
}

/*
 * A system call of a user: sc #n, the arguments above the return address on the stack of the user.
 */
syscall(ar0)
	register int *ar0;
{
	extern int nsysent;
	register int code;
	register struct sysent *callp;
	time_t syst;
	register caddr_t opc;	/* original pc for restarting syscalls */

#ifdef UCB_METER
	cnt.v_syscall++;
#endif

	syst = u.u_ru.ru_stime;
	u.u_fpsaved = 0;
	u.u_ar0 = ar0;
	u.u_error = 0;
	opc = (caddr_t)ar0[PC] - 2;		/* opc now points at syscall */
	code = ar0[IDENT_] & 0377;		/* bottom 8 bits are index */
	if (code >= nsysent)
		callp = &sysent[0];		/* indir (illegal) */
	else
		callp = &sysent[code];
	if (callp->sy_narg)
		copyin((caddr_t)ar0[SP] + 2, (caddr_t)u.u_arg, callp->sy_narg * NBPW);
	u.u_r.r_val1 = 0;
	u.u_r.r_val2 = ar0[R3];
	if (setjmp(&u.u_qsave) == 0) {
		(*callp->sy_call)();
#ifdef	DIAGNOSTIC
		if (hasmap)
			panic("hasmap");
#endif
	}
	switch (u.u_error) {
	case 0:
		ar0[RPS] &= ~PSL_C;
		ar0[R2] = u.u_r.r_val1;
		ar0[R3] = u.u_r.r_val2;
		break;
	case ERESTART:
		ar0[PC] = (int)opc;
		break;
	case EJUSTRETURN:
		break;
	default:
		ar0[RPS] |= PSL_C;
		ar0[R2] = u.u_error;
		break;
	}
	userret(ar0, syst);
}

/*
 * sc #255: the overlay in r0 (0: none) is mapped, the one before comes back in r0.  The fast path
 * of mch_trap.s does this without coming here; here end the calls it refuses: a program without
 * overlays or a number it does not have get SIGEMT.
 */
emt(ar0)
	register int *ar0;
{
	register int n = ar0[R0];

	u.u_ar0 = ar0;
	if (u.u_ovdata.uo_ovbase == 0 || (u_int)n > NOVL || (n &&
	    u.u_ovdata.uo_ov_offst[n] == u.u_ovdata.uo_ov_offst[n - 1])) {
		psignal(u.u_procp, SIGEMT);
		u.u_fpsaved = 0;
		userret(ar0, u.u_ru.ru_stime);
		return;
	}
	ar0[R0] = u.u_ovdata.uo_curov;
	u.u_ovdata.uo_curov = n;
	choverlay(RO);
}

/*
 * The interrupts of the U880.  They only come at level 0 (VIE is off at every other level); the
 * level of the message is set for the handler and 0 again after it.
 */
intr(ar0)
	register int *ar0;
{
	register int ident = ar0[IDENT_];

	switch (ident & 0xff) {
	case V_CLOCK:
		(void) splclock();
		clkintr(ar0, (ident >> 8) & 0xff);
		break;
	case V_DISK:
		(void) splbio();
		mdintr();
		break;
	case V_KEY:
		(void) spltty();
		cnrint(makedev(0, 0), (ident >> 8) & 0xff);
		break;
	default:
		(void) _splhigh();
		printf("stray interrupt %x\n", ident);
		break;
	}
	/*
	 * The way out: the level falls to 0 (with the software clock done by hardclock); a user
	 * program that has to give up the processor does it here.
	 */
	if (USERMODE(ar0[RPS]) && runrun) {
		(void) _spl0();
		u.u_fpsaved = 0;
		u.u_ar0 = ar0;
		userret(ar0, u.u_ru.ru_stime);
		stkcheck();
	}
	setlevel0();
}

/*
 * No floating point unit: the decided answer to an extended instruction until the emulation of
 * MUTOS-plus is taken over.
 */
fptrap()
{
	return (SIGILL);
}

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
