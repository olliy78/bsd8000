! BSD 8000: in the place of sys/pdp/mch_xxx.s: setjmp and longjmp, the interrupt levels, halt, the      !
! announcement of a message to the U880, registers for a dump.  The routines of later packages are       !
! stubs (stubs.c).                                                                                      !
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
	WV	:= wval
X	_u	W
X	_cpulvl	W
X	_regsave	W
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
! Interrupt levels (doc/design.md, section 7): level 0 is latch 0 and VIE on, every level n above 0 is !
! latch n and VIE off.  Raising: VIE off first, then the latch.  Lowering to 0: the latch first.  Each  !
! returns the old level.  An interrupt can only come at level 0, and it leaves the level as it was.     !
! The C names are _splN (label __splN) and splN (label _splN).                                          !
G	__splnet	PR
E
__splnet:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#2
	ld	r1,#%C2
	out	%0080,r1
	ret
end __splnet
G	__splsoftclock	PR
E
__splsoftclock:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#1
	ld	r1,#%C1
	out	%0080,r1
	ret
end __splsoftclock
G	_splbio	PR
E
_splbio:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#5
	ld	r1,#%C5
	out	%0080,r1
	ret
end _splbio
G	_spltty	PR
E
_spltty:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#5
	ld	r1,#%C5
	out	%0080,r1
	ret
end _spltty
G	_splclock	PR
E
_splclock:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#6
	ld	r1,#%C6
	out	%0080,r1
	ret
end _splclock
G	_splhigh	PR
E
_splhigh:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#7
	ld	r1,#%C7
	out	%0080,r1
	ret
end _splhigh
G	__splhigh	PR
E
__splhigh:
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,#7
	ld	r1,#%C7
	out	%0080,r1
	ret
end __splhigh
G	__spl0	PR
E
__spl0:
	jr	_spl0
end __spl0
G	_spl0	PR
E
_spl0:
	di	vi
	ld	r2,_cpulvl
	ld	r1,#%C0
	out	%0080,r1
	ld	_cpulvl,#0
	ei	vi
	ret
end _spl0
G	_splx	PR
E
_splx:
	ld	r3,%2(r15)
	test	r3
	jr	eq,_spl0
	di	vi
	ld	r2,_cpulvl
	ld	_cpulvl,r3
	ld	r1,#%C0
	or	r1,r3
	out	%0080,r1
	ret
end _splx
! announce the message whose address is at 0006: a pulse of INT-16 (bit 4 of the latch) !
G	_intr16	PR
E
_intr16:
	ld	r1,#%D0
	or	r1,_cpulvl
	out	%0080,r1
	nop
	nop
	nop
	nop
	res	r1,#4
	out	%0080,r1
	ret
end _intr16
! level 0 again at the end of an interrupt; iret turns the vectored interrupt on !
G	_setlevel0	PR
E
_setlevel0:
	ld	_cpulvl,#0
	ld	r1,#%C0
	out	%0080,r1
	ret
end _setlevel0
! wait for an interrupt: the caller has set level 0 !
G	_waitint	PR
E
_waitint:
	halt
	ret
end _waitint
G	_halt	PR
E
_halt:
	di	vi
halted:
	halt
	jr	halted
end _halt
G	_noop	PR
E
_noop:
	ret
end _noop
! r0 to r15 of the caller into regsave (dumps and panic) !
G	_saveregs	PR
E
_saveregs:
	ldm	_regsave,r0,#16
	ret
end _saveregs
G	_savestate	PR
E
_savestate:
	jr	_saveregs
end _savestate
! mapper fault word (SIN, special I/O: the assembler has no name for it) !
G	_mapfault	PR
E
_mapfault:
	WV %3B05;WV %0000
	ld	r2,r0
	ret
end _mapfault
end mch_xxx
