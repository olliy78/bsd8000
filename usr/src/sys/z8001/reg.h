/*
 * BSD 8000: location of the registers of the user in the trap frame, relative to r0 (doc/design.md,
 * section 6).  Usage is u.u_ar0[XX]; the names are those of sys/pdp/reg.h where the shared code
 * uses them.
 */
#define	R0	0
#define	R1	1
#define	R2	2
#define	R3	3
#define	R4	4
#define	R5	5
#define	R6	6
#define	R7	7
#define	R8	8
#define	R9	9
#define	R10	10
#define	R11	11
#define	R12	12
#define	R13	13
#define	R14	14		/* frame pointer */
#define	SP	15		/* stack pointer of the user */
#define	IDENT_	16		/* identifier of the trap; the low byte of sc #n */
#define	RPS	17		/* FCW */
#define	PCSEG	18
#define	PC	19
#define	NREGS	20		/* words of the frame */

/* why the common entry of mch_trap.s was taken: second argument of trapc() (z8001/trap.c) */
#define	K_EPU	0		/* extended instruction */
#define	K_PRIV	1		/* privileged or illegal instruction */
#define	K_SC	2		/* system call */
#define	K_SEGT	3		/* segment trap */
#define	K_NMI	4
#define	K_NVI	5
#define	K_VI	6		/* vectored interrupt of the U880 */
