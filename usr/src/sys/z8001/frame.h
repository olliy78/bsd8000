/*
 * BSD 8000: the frames of the Z8001 (doc/ccom.md, section 6; doc/design.md, section 6).
 */

/* the frame of a C function, from the frame pointer downwards: csv saves r8 to r13 below the old r14 */
struct frame {
	int	fr_savr8;
	int	fr_savr9;
	int	fr_savr10;
	int	fr_savr11;
	int	fr_savr12;
	int	fr_savr13;
	int	fr_savfp;		/* saved frame pointer: 0(r14) */
	int	fr_savpc;		/* return address: 2(r14) */
};

/* what a trap leaves on the kernel stack; u.u_ar0 points at tf_r[0] (machine/reg.h) */
struct trapframe {
	int	tf_r[15];		/* r0 to r14 */
	int	tf_sp;			/* stack pointer of the user */
	int	tf_ident;		/* identifier of the trap */
	int	tf_fcw;
	int	tf_pcseg;
	int	tf_pc;
};
