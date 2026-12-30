! Give up the entries of the side table of gen/ovhndlr.s that were made after the position in r2 (longjmp: saved by !
! setjmp; vfork: by the parent).  The table is a stack in time, so these are the ones above r2.  r2 = 0: no thunk had !
! been called then.  r4 and r5 are used; nothing happens in a program without overlays (ovtop stays 0). !
ovfix_ module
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
X	ovtop	W
X	ovbase	W
G	__ovfix	PR
E
__ovfix:
	ld	r4,ovtop
	test	r4
	jr	eq,l_done
	test	r2
	jr	ne,l_from
	ld	r2,ovbase
l_from:
	ld	r5,r2
l_next:
	cp	r5,r4
	jr	uge,l_set
	clr	@r5
	add	r5,#8
	jr	l_next
l_set:
	ld	ovtop,r2
l_done:
	ret
end __ovfix
end ovfix_
