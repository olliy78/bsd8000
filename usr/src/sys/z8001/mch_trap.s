! BSD 8000: entries of the traps and interrupts, in the place of sys/pdp/mch_trap.s.              !
!                                                                                                 !
! The CPU pushes PC, PC segment, FCW and identifier on the system stack (RR14 of the segmented   !
! system mode, R14 = 0 set by start; the R14 of non segmented code is another register, so the    !
! frame pointer of C never chooses the stack segment).  The entry adds r0 to r14 and the stack   !
! pointer of the user: struct trapframe (machine/frame.h), u.u_ar0 points at it.  All of it is   !
! in the base, in segment 0; C does the rest (trap.c), and iret returns into the overlay the     !
! trap came from.                                                                                !
mch_trap module
$NONSEGMENTED
#include <machine/reg.h>
constant
	X	:= external
	W	:= word
	I	:= internal
	G	:= global
	L	:= label
	E	:= entry
	PR	:= procedure
	WV	:= wval
X	_trapc	PR
G	_tepu	PR
E
_tepu:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_EPU
	jp	_call
end _tepu
G	_tpriv	PR
E
_tpriv:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_PRIV
	jp	_call
end _tpriv
G	_tsc	PR
E
_tsc:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_SC
	jp	_call
end _tsc
G	_tsegt	PR
E
_tsegt:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_SEGT
	jp	_call
end _tsegt
G	_tnmi	PR
E
_tnmi:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_NMI
	jp	_call
end _tnmi
G	_tnvi	PR
E
_tnvi:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_NVI
	jp	_call
end _tnvi
G	_tvi	PR
E
_tvi:
	sub	r15,#32
	ldm	@r15,r0,#15
	ld	r2,#K_VI
	jp	_call
end _tvi
G	_call	PR
E
_call:
	ldctl	r0,nspoff
	ld	%1E(r15),r0
	ld	r3,r15
	push	@r15,r2
	push	@r15,r3
	call	_trapc
	inc	r15,#4
	di	vi
	ld	r0,%1E(r15)
	ldctl	nspoff,r0
	ldm	r0,@r15,#15
	add	r15,#32
	ldps	irpsw
irlab:
	iret
end _call
! ldps into the segmented mode needs no register: iret is only defined there !
$SECTION mch_trap_d
I
irpsw	L
irpsw:
WV %C000;WV irlab
$SDEFAULT
end mch_trap
