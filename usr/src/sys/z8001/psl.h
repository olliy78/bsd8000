/*
 * BSD 8000: the program status word of the Z8001 is the flag and control word (FCW).  The names are
 * those of sys/pdp/psl.h where the shared code uses them.
 */
#ifndef _PSL_
#define	_PSL_

#define	PSL_C		0x0080		/* carry flag */
#define	PSL_Z		0x0040		/* zero flag */
#define	PSL_N		0x0020		/* sign flag */
#define	PSL_V		0x0010		/* parity or overflow flag */
#define	PSL_ALLCC	0x00fc		/* all condition flags: C, Z, S, P/V, D, H */
#define	PSL_NVIE	0x0800		/* non vectored interrupt enable */
#define	PSL_VIE		0x1000		/* vectored interrupt enable: set at spl0 only */
#define	PSL_EPU		0x2000		/* extended processor unit */
#define	PSL_SYSTEM	0x4000		/* system mode */
#define	PSL_SEG		0x8000		/* segmented mode */

/*
 * There is no trace bit and no mode field to set, so a ptrace write of the status word changes the
 * condition flags only (doc/design.md, section 6).
 */
#define	PSL_T		0
#endif
