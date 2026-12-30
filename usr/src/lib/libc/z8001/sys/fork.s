! pid = fork(): the parent resumes two bytes behind the child (doc/syscall.md, section 2). !
fork_ module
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
G	_fork	PR
E
_fork:
	sc	#2
	jr	l_child
	jp	c,x_error
	ret
l_child:
	xor	r2,r2
	ret
end _fork
end fork_
