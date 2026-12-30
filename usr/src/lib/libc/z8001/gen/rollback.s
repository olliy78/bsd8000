! rollback(fp in r2): walk the frame chain from r14 to the frame fp and load r8 to r13 from the frame nested in it, !
! so that they have the values they had at its last call (pdp/gen/rollback.s).  r14 = fp: nothing to do.  A chain that !
! ends before fp is found is a botched longjmp.  Uses r4 and r5 only. !
rollback_ module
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
X	_abort	PR
G	rollback	PR
E
rollback:
	cp	r14,r2
	jr	eq,l_done
	ld	r4,r14
l_walk:
	ld	r5,@r4
	cp	r5,r2
	jr	eq,l_found
	ld	r4,r5
	test	r4
	jr	ne,l_walk
	call	_longjmperror
	call	_abort
	halt
l_found:
	ldm	r8,%FFF4(r4),#6
l_done:
	ret
end rollback
end rollback_
