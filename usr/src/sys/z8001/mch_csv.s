! BSD 8000: register save and restore for c1 (csv, cret, as in lib/libc/z8001/crt/csv.s) and the      !
! handler of the kernel overlays, in the place of sys/pdp/mch_csv.s (doc/design.md, section 3; the      !
! method is that proved in doc/experiments/kernel_overlay).                                             !
!                                                                                                       !
! A kernel overlay is a system segment (5, 6, 7): the base text and all data are the same in the        !
! segments 0, 5, 6 and 7, and the current overlay is the segment of the PC.  ld -k makes a thunk in the !
! base for every function of an overlay that is called from outside its overlay or by address:          !
!                                                                                                       !
!	_f:	ld r4,#function; ld r1,#segment << 8; jp kov                                            !
!                                                                                                       !
! kov keeps the return address and the segment of the caller in the return stack of the u page          !
! (MM_KRETSTACK, u.u_kovsp is one past the newest entry), not in the stack frame, so that the frame    !
! of the function is that of a direct call.  An entry is reserved before it is filled and read before  !
! it is released, so an interrupt may use the stack at any point.  Arguments are on the stack, so kov  !
! may change r0, r1 and r4 to r7; the result (r2, rr2) is not touched.  The segmented mode is on for   !
! the one jump that changes the segment.                                                                !
mch_csv module
$NONSEGMENTED
#include <machine/memmap.h>
#include "assym.h"
constant
	FP	:= r14
	SP	:= r15
	X	:= external
	W	:= word
	G	:= global
	I	:= internal
	PR	:= procedure
	E	:= entry
X	_u	W
G	csv	PR
E
csv:
	ld	r1,@r15
	dec	r15,#12
	ldm	@r15,r8,#7
	ld	r5,r15
	inc	r5,#12
	ld	r14,r5
	jp	@r1
end csv
G	cret	PR
E
cret:
	ld	r5,r14
	ldm	r8,%FFF4(r5),#7
	ld	r15,r5
	inc	r15,#2
	ret
end cret
G	kov	PR
E
kov:
	pop	r5,@r15
	push	@r15,#kovret
	ld	r7,_u+U_KOVSP
	inc	r7,#MM_KRETENTRY
	ld	_u+U_KOVSP,r7
	ldctl	r0,fcw
	ld	r6,r0
	set	r6,#15
	ldctl	fcw,r6
	ldar	r2,kov
	ld	r6,r2
	ld	r2,r1
	ld	r3,#kov1
	jp	@r2
kov1:
	ldctl	fcw,r0
	ld	%FFFC(r7),r5
	ld	%FFFE(r7),r6
	jp	@r4
kovret:
	ld	r7,_u+U_KOVSP
	ld	r5,%FFFC(r7)
	ld	r4,%FFFE(r7)
	dec	r7,#MM_KRETENTRY
	ld	_u+U_KOVSP,r7
	ldctl	r0,fcw
	ld	r1,r0
	set	r1,#15
	ld	r6,r4
	ld	r7,#kovr1
	ldctl	fcw,r1
	jp	@r6
kovr1:
	ldctl	fcw,r0
	jp	@r5
end kov
end mch_csv
