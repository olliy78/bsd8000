! val = _setjmp(env), _longjmp(env, val) (pdp/gen/_setjmp.s): no signal mask.  env[0] overlay, [1] frame pointer, !
! [2] stack pointer, [3] return address, [4] top of the overlay side table (gen/ovhndlr.s).  Base only. !
_setjmp_ module
$NONSEGMENTED
constant
	FP	:= r14
	SP	:= r15
	X	:= external
	A	:= array
	B	:= byte
	W	:= word
	BV	:= bval
	WV	:= wval
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
X	_longjmperror	PR
X	rollback	PR
X	__ovfix	PR
X	ovtop	W
G	__setjmp	PR
E
__setjmp:
	ld	r1,%2(r15)
	ld	r2,ovtop
	ld	%8(r1),r2
	clr	@r1
	test	r2
	jr	eq,l_store
	xor	r0,r0
	sc	#%FF
	ld	@r1,r0
	sc	#%FF
l_store:
	ld	%2(r1),r14
	ld	r2,r15
	inc	r2,#2
	ld	%4(r1),r2
	ld	r2,@r15
	ld	%6(r1),r2
	xor	r2,r2
	ret
end __setjmp
G	__longjmp	PR
E
__longjmp:
	ld	r1,%2(r15)
	ld	r3,%4(r15)
	ld	r2,%2(r1)
	call	rollback
	ld	r2,%8(r1)
	call	__ovfix
	ld	r0,@r1
	test	r0
	jr	eq,l_nomap
	sc	#%FF
l_nomap:
	test	r3
	jr	ne,l_val
	ldk	r3,#1
l_val:
	ld	r4,%6(r1)
	ld	r14,%2(r1)
	ld	r15,%4(r1)
	ld	r2,r3
	jp	@r4
end __longjmp
end _setjmp_
