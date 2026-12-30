! ptrace(request, pid, addr, data): -1 is a value too, so errno is cleared first. !
ptrace_ module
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
X	_errno	W
G	_ptrace	PR
E
_ptrace:
	clr	_errno
	sc	#%1A
	jp	c,x_error
	ret
end _ptrace
end ptrace_
