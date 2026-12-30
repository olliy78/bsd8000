kfall_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	X	:= external
	E	:= entry
	PR	:= procedure
X	_ovf	PR
G	_falls	PR
E
_falls:
	nop
end _falls
G	_under	PR
E
_under:
	push	@SP,%2(SP)
	call	_ovf
	inc	SP,#2
	ret
end _under
G	_asmjr	PR
E
_asmjr:
	cp	r2,#0
	jr	ne,aj1
	ret
aj1:
	jp	_under
end _asmjr
end kfall_
