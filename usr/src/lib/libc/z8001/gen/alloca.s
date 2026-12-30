! alloca(size) (pdp/gen/alloca.s): moves the return address and the size down.  The caller removes the size, so the !
! area starts at its r15.  Not to be called while arguments are being pushed. !
alloca_ module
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
G	_alloca	PR
E
_alloca:
	pop	r0,@r15
	pop	r1,@r15
	sub	r15,r1
	and	r15,#%FFFE
	push	@r15,r1
	push	@r15,r0
	ld	r2,r15
	inc	r2,#4
	ret
end _alloca
end alloca_
