/*
 * struct sigcontext of doc/syscall.md.  <signal.h> still has the one of PL500 for the PDP-11, which its machdep.c uses
 * (to be changed with the kernel).
 */
struct z8ctx {
	int	zc_onstack;
	long	zc_mask;
	int	zc_sp;
	int	zc_fp;
	int	zc_r[8];
	int	zc_pc;
	int	zc_ps;
	int	zc_ovno;
};
