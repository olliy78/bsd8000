! pipe(fd): the two descriptors come in r2 and r3. !
pipe_ module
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
G	_pipe	PR
E
_pipe:
	sc	#%2A
	jp	c,x_error
	ld	r1,%2(r15)
	ld	@r1,r2
	ld	%2(r1),r3
	xor	r2,r2
	ret
end _pipe
end pipe_
