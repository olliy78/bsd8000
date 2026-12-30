! Unsigned long division and remainder for c1: uldiv(a, b), ulrem(a, b), ualdiv(p, b), ualrem(p, b). !
! udl: rr6 / rr4 -> quotient rr2, remainder rr0.  divl is signed: divide a/2 (the quotient of a divisor !
! below 2^31 then fits) and correct by one; a divisor of 2^31 and more goes at most once. !
uldiv_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	WV	:= wval
I	udl	PR
E
udl:
	testl	rr4
	jp	mi,udlbig
	xor	r0,r0
	xor	r1,r1
	ldl	rr2,rr6
	srll	rr2,#1
	divl	rq0,rr4
	addl	rr2,rr2
	addl	rr0,rr0
	bit	r7,#0
	jp	eq,udlcmp
	set	r1,#0
udlcmp:
	cpl	rr0,rr4
	jp	ult,udlret
	subl	rr0,rr4
	set	r3,#0
udlret:
	ret
udlbig:
	ldl	rr0,rr6
	xor	r2,r2
	xor	r3,r3
	cpl	rr0,rr4
	jp	ult,udlret
	subl	rr0,rr4
	ld	r3,#1
	ret
end udl
G	_uldiv	PR
E
_uldiv:
	ldl	rr6,%2(SP)
	ldl	rr4,%6(SP)
	call	udl
	ret
end _uldiv
G	_ulrem	PR
E
_ulrem:
	ldl	rr6,%2(SP)
	ldl	rr4,%6(SP)
	call	udl
	ldl	rr2,rr0
	ret
end _ulrem
G	_ualdiv	PR
E
_ualdiv:
	ld	r6,%2(SP)
	ldl	rr4,%4(SP)
	ldl	rr6,@r6
	call	udl
	ld	r6,%2(SP)
	ldl	@r6,rr2
	ret
end _ualdiv
G	_ualrem	PR
E
_ualrem:
	ld	r6,%2(SP)
	ldl	rr4,%4(SP)
	ldl	rr6,@r6
	call	udl
	ld	r6,%2(SP)
	ldl	rr2,rr0
	ldl	@r6,rr2
	ret
end _ualrem
end uldiv_
