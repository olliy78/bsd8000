! ultof(x): unsigned long -> double (result in f0).  Convert as signed and add 2^32 when bit 31 is set. !
ultof_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	WV	:= wval
G	_ultof	PR
E
_ultof:
	ldl	rr2,%2(SP)
	fldil	f0,rr2
	testl	rr2
	jp	pl,ultret
	faddd	f0,two32
ultret:
	ret
end _ultof
I
two32:
WV %41F0;WV %0;WV %0;WV %0
end ultof_
