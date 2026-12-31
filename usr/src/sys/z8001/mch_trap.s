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
#include <machine/memmap.h>
#include "assym.h"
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
X	_u	W
X	suser	PR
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
! sc #255 of a user, the change of the overlay of a program: a fast path of its own !
	cp	@r15,#%7FFF
	jr	ne,tsc1
	bit	%2(r15),#14
	jr	nz,tsc1
	sub	r15,#24
	ldm	@r15,r1,#12
! MM_UOVTAB: 15 pairs of first click and pages, the pages of the overlay region (0: none) and !
! its first page (+100H: instructions and data are one space, map both)                        !
	test	MM_UOVTAB+60
	jr	eq,tscno
	cp	r0,#15
	jr	ugt,tscno
	ld	r5,#0
	ld	r6,#0
	test	r0
	jr	eq,tsc0
	ld	r1,r0
	sll	r1,#2
	ld	r5,MM_UOVTAB-4(r1)
	ld	r6,MM_UOVTAB-2(r1)
	test	r6
	jr	eq,tscno
tsc0:
	ld	r3,MM_UOVTAB+60
	ld	r7,MM_UOVTAB+62
	ld	r9,r7
	and	r7,#%FF
	and	r9,#%100
	srl	r5,#6
	ld	r10,_u+U_CUROV
	ld	_u+U_CUROV,r0
	ld	r0,r10
tscl:
	ld	r2,#0
	test	r6
	jr	eq,tscw
! the word of the page r5: page << 8, bits 8 and 9 of the page in bits 3 and 4, valid !
	ld	r2,r5
	ld	r11,r5
	sll	r2,#8
	and	r11,#%300
	srl	r11,#5
	or	r2,r11
	or	r2,#1
	inc	r5,#1
	dec	r6,#1
tscw:
	ld	r12,r2
	ld	r1,r7
	call	suser
	test	r9
	jr	eq,tscn
	ld	r2,r12
	ld	r1,r7
	add	r1,#16
	call	suser
tscn:
	inc	r7,#1
	dec	r3,#1
	jr	ne,tscl
	ldm	r1,@r15,#12
	add	r15,#24
	ldps	irpsw
tscno:
	ldm	r1,@r15,#12
	add	r15,#24
tsc1:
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
