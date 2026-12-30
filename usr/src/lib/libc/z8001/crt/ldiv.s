! Long multiplication, division and remainder for c1, used where a statement does not fit into the registers with !
! the inline instructions: lmul(a, b), ldiv(a, b), lrem(a, b) and for a op= b: almul(p, b), aldiv(p, b), alrem(p, b). !
ldiv_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	WV	:= wval
G	_lmul	PR
E
_lmul:
	ldl	rr2,%2(SP)
	multl	rq0,%6(SP)
	ret
end _lmul
G	_ldiv	PR
E
_ldiv:
	ldl	rr2,%2(SP)
	extsl	rq0
	divl	rq0,%6(SP)
	ret
end _ldiv
G	_lrem	PR
E
_lrem:
	ldl	rr2,%2(SP)
	extsl	rq0
	divl	rq0,%6(SP)
	ldl	rr2,rr0
	ret
end _lrem
G	_almul	PR
E
_almul:
	ld	r6,%2(SP)
	ldl	rr2,@r6
	multl	rq0,%4(SP)
	ldl	@r6,rr2
	ret
end _almul
G	_aldiv	PR
E
_aldiv:
	ld	r6,%2(SP)
	ldl	rr2,@r6
	extsl	rq0
	divl	rq0,%4(SP)
	ldl	@r6,rr2
	ret
end _aldiv
G	_alrem	PR
E
_alrem:
	ld	r6,%2(SP)
	ldl	rr2,@r6
	extsl	rq0
	divl	rq0,%4(SP)
	ldl	rr2,rr0
	ldl	@r6,rr2
	ret
end _alrem
end ldiv_
