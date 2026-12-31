/*
 * BSD 8000: offsets and constants for the assembler sources, as sys/pdp/genassym.c.  Its output is
 * assym.h.  The numbers are decimal, without a point, as the assembler reads them.
 */

#include "param.h"
#include "../machine/seg.h"
#include "user.h"
#include <stdio.h>

main()
{
	struct user *up = 0;

	printf("#define U_AR0 %u\n", &up->u_ar0);
	printf("#define U_PROCP %u\n", &up->u_procp);
	printf("#define U_QSAVE %u\n", &up->u_qsave);
	printf("#define U_SSAVE %u\n", &up->u_ssave);
	printf("#define U_RSAVE %u\n", &up->u_rsave);
	printf("#define U_KOVSP %u\n", &up->u_kovsp);
	printf("#define U_NOFAULT %u\n", &up->u_nofault);
	printf("#define U_CUROV %u\n", &up->u_ovdata.uo_curov);
	printf("#define U_SIZE %u\n", sizeof(struct user));
	exit(0);
}
