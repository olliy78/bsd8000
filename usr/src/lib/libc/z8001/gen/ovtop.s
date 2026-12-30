! The top of the side table of gen/ovhndlr.s and its base, apart from the overlay code so that setjmp, longjmp and !
! vfork can use them without bringing it into a program.  Both are 0 until a thunk is called. !
ovtop_ module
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
$SECTION ovtop_d
G
ovtop	L
ovtop:
I
WV	0
G
ovbase	L
ovbase:
I
WV	0
end ovtop_
