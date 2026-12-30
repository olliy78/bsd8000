! Unsigned int division and remainder for c1: udiv(a, b), urem(a, b), and for a /= b, a %= b: !
! uadiv(p, b), uarem(p, b).  Division by zero is not caught, as with the signed div instruction. !
! A 16 bit divide would overflow for quotients of 32768 and more, so divide 64 by 32 bits. !
udiv_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	WV	:= wval
G	_udiv	PR
E
_udiv:
	ld	r3,%2(SP)
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	r2,r3
	ret
end _udiv
G	_urem	PR
E
_urem:
	ld	r3,%2(SP)
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	r2,r1
	ret
end _urem
G	_uadiv	PR
E
_uadiv:
	ld	r6,%2(SP)
	ld	r3,@r6
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	@r6,r3
	ld	r2,r3
	ret
end _uadiv
G	_uarem	PR
E
_uarem:
	ld	r6,%2(SP)
	ld	r3,@r6
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	@r6,r1
	ld	r2,r1
	ret
end _uarem
end udiv_
