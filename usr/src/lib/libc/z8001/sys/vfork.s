! pid = vfork(): the child runs on the stack of the parent, so the return address stays in r1.  The position of the !
! overlay side table is that of the parent again when it goes on (the child may have called thunks). !
vfork_ module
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
X	__ovfix	PR
X	ovtop	W
X	savtop	W
G	_vfork	PR
E
_vfork:
	pop	r1,@r15
	ld	r2,ovtop
	ld	savtop,r2
	sc	#%42
	jr	l_child
	jr	c,l_fail
	ld	r3,r2
	ld	r2,savtop
	call	__ovfix
	ld	r2,r3
	jp	@r1
l_child:
	xor	r2,r2
	jp	@r1
l_fail:
	push	@r15,r1
	jp	x_error
end _vfork
end vfork_
