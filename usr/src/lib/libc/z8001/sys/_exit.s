! _exit(status), and the common error return of the call stubs (pdp/sys/_exit.s): r2 is the error number, -1 is returned !
! in r2 and r3, which is also a long -1. !
_exit_ module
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
X	_errno	W
G	__exit	PR
E
__exit:
	sc	#1
	halt
end __exit
G	x_norm	PR
E
x_norm:
	jr	c,x_error
	ret
end x_norm
G	x_error	PR
E
x_error:
	ld	_errno,r2
	ld	r2,#%FFFF
	ld	r3,#%FFFF
	ret
end x_error
end _exit_
