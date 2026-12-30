! brk(addr) (pdp/sys/brk.s): not below minbrk; curbrk (sys/sbrk.s) is the break that was set.  The call 69 takes the !
! new break. !
brk_ module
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
X	x_error	PR
X	curbrk	W
X	minbrk	W
G	_brk	PR
E
_brk:
	ld	r2,%2(r15)
	cp	r2,minbrk
	jr	uge,l_ask
	ld	r2,minbrk
	ld	%2(r15),r2
l_ask:
	sc	#%45
	jp	c,x_error
	ld	r2,%2(r15)
	ld	curbrk,r2
	xor	r2,r2
	ret
end _brk
end brk_
