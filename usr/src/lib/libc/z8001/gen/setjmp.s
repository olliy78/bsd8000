! val = setjmp(env), longjmp(env, val) (pdp/gen/setjmp.s).  jmp_buf is a struct sigcontext (doc/syscall.md): !
! offsets 0 sc_onstack, 2 sc_mask, 6 sc_sp, 8 sc_fp, 10 sc_r[8], 26 sc_pc, 28 sc_ps, 30 sc_ovno.  sc_r[4] (byte 18) !
! keeps the top of the overlay side table (gen/ovhndlr.s); longjmp restores r8 to r13 from the frames and then calls !
! sigreturn.  Both must be in the base of a program with overlays. !
setjmp_ module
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
X	_sigaltstack	PR
X	_sigprocmask	PR
X	_sigreturn	PR
X	_longjmperror	PR
X	_abort	PR
X	rollback	PR
X	__ovfix	PR
X	ovtop	W
G	_setjmp	PR
E
_setjmp:
	sub	r15,#6
	ld	r2,r15
	push	@r15,r2
	push	@r15,#0
	call	_sigaltstack
	inc	r15,#4
	ld	r3,%4(r15)
	ld	r1,%8(r15)
	ld	@r1,r3
	inc	r1,#2
	push	@r15,r1
	push	@r15,#0
	push	@r15,#3
	call	_sigprocmask
	add	r15,#%C
	ld	r1,%2(r15)
	ld	r2,r15
	inc	r2,#2
	ld	%6(r1),r2
	ld	%8(r1),r14
	ld	r2,@r15
	ld	%1A(r1),r2
	clr	%1C(r1)
	ld	r2,ovtop
	ld	%12(r1),r2
	clr	%1E(r1)
	test	r2
	jr	eq,l_done
	! the current overlay: unmap (the old number comes back in r0) and map it again !
	xor	r0,r0
	sc	#%FF
	ld	%1E(r1),r0
	sc	#%FF
l_done:
	xor	r2,r2
	ret
end _setjmp
G	_longjmp	PR
E
_longjmp:
	ld	r1,%2(r15)
	ld	r2,%8(r1)
	call	rollback
	ld	r3,%4(r15)
	test	r3
	jr	ne,l_val
	ldk	r3,#1
l_val:
	ld	%E(r1),r3
	ld	r2,%12(r1)
	call	__ovfix
	push	@r15,r1
	call	_sigreturn
	call	_longjmperror
	call	_abort
	halt
end _longjmp
end setjmp_
