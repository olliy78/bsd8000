! sbrk(incr) (pdp/sys/sbrk.s): returns the old break.  curbrk is the break that was set, minbrk the lowest one (the end !
! of BSS); brk() is in sys/brk.s. !
sbrk_ module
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
X	_end	PR
G	_sbrk	PR
E
_sbrk:
	ld	r2,%2(r15)
	test	r2
	jr	eq,l_old
	add	r2,curbrk
	push	@r15,r2
	push	@r15,r2
	sc	#%45
	jr	c,l_bad
	inc	r15,#4
l_old:
	ld	r2,curbrk
	ld	r3,%2(r15)
	add	r3,curbrk
	ld	curbrk,r3
	ret
l_bad:
	inc	r15,#4
	jp	x_error
end _sbrk
$SECTION sbrk_d
G
curbrk	L
curbrk:
I
WV	_end
G
minbrk	L
minbrk:
I
WV	_end
end sbrk_
