! BSD 8000: setjmp and longjmp of the kernel, in the place of sys/pdp/mch_xxx.s.  The other routines of !
! that file are stubs (stubs.c) until the packages that write them.                                     !
!                                                                                                       !
!	setjmp(label)		returns 0; longjmp(label) makes it return 1                              !
!	label_t (h/types.h)	pc, r8 to r15, one word: segment of the caller (bits 8 to 14) and the    !
!				number of entries of the return stack of the overlays (bits 0 to 7)      !
!                                                                                                       !
! Both are in the base.  longjmp takes the return stack back to the entries of setjmp and returns in   !
! the segment setjmp was called in, which may be an overlay.                                            !
mch_xxx module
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
G	_setjmp	PR
E
_setjmp:
	ld	r1,%2(r15)
	ld	r2,@r15
	ld	@r1,r2
	inc	r1,#2
	ldm	@r1,r8,#8
	add	r1,#16
	ldctl	r0,fcw
	ld	r4,r0
	set	r4,#15
	ldctl	fcw,r4
	ldar	r2,_setjmp
	ldctl	fcw,r0
	and	r2,#%7F00
	ld	r3,_u+U_KOVSP
	sub	r3,#MM_KRETSTACK
	srl	r3,#2
	or	r2,r3
	ld	@r1,r2
	xor	r2,r2
	ret
end _setjmp
G	_longjmp	PR
E
_longjmp:
	ld	r1,%2(r15)
	ld	r7,@r1
	inc	r1,#2
	ldm	r8,@r1,#8
	add	r1,#16
	ld	r2,@r1
	ld	r3,r2
	and	r3,#%FF
	sll	r3,#2
	add	r3,#MM_KRETSTACK
	ld	_u+U_KOVSP,r3
	and	r2,#%7F00
	inc	r15,#2
	ldctl	r0,fcw
	ld	r6,r0
	set	r6,#15
	ld	r4,r2
	ld	r5,#lj1
	ldctl	fcw,r6
	jp	@r4
lj1:
	ldctl	fcw,r0
	ldk	r2,#1
	jp	@r7
end _longjmp
end mch_xxx
