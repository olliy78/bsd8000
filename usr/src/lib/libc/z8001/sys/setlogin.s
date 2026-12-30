! setlogin(name): getlogin() forgets what it has cached. !
setlogin_ module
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
X	x_norm	PR
X	__logname_valid	W
G	_setlogin	PR
E
_setlogin:
	clr	__logname_valid
	sc	#%2B
	jp	c,x_norm
	ret
end _setlogin
end setlogin_
