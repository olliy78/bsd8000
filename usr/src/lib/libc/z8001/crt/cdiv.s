! /=, %= and >>= on a char lvalue: op(p, n) -> the new value.  The lvalue is extended before the operation: !
! s...b signed char, signed n;  su...b signed char, unsigned n (the extended value is taken as unsigned); !
! u...b unsigned char. !
cdiv_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	WV	:= wval
G	_sdivb	PR
E
_sdivb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	exts	rr2
	div	rr2,%4(SP)
	extsb	r3
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _sdivb
G	_sremb	PR
E
_sremb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	exts	rr2
	div	rr2,%4(SP)
	ld	r3,r2
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _sremb
G	_sshrb	PR
E
_sshrb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	ld	r5,%4(SP)
	neg	r5
	sda	r3,r5
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _sshrb
G	_sudivb	PR
E
_sudivb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _sudivb
G	_suremb	PR
E
_suremb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	r3,r1
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _suremb
G	_sushrb	PR
E
_sushrb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	extsb	r3
	ld	r5,%4(SP)
	neg	r5
	sdl	r3,r5
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _sushrb
G	_udivb	PR
E
_udivb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	xorb	rh3,rh3
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _udivb
G	_uremb	PR
E
_uremb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	xorb	rh3,rh3
	xor	r0,r0
	xor	r1,r1
	xor	r2,r2
	xor	r4,r4
	ld	r5,%4(SP)
	divl	rq0,rr4
	ld	r3,r1
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _uremb
G	_ushrb	PR
E
_ushrb:
	ld	r6,%2(SP)
	ldb	rl3,@r6
	xorb	rh3,rh3
	ld	r5,%4(SP)
	neg	r5
	sdl	r3,r5
	ldb	@r6,rl3
	ld	r2,r3
	ret
end _ushrb
end cdiv_
