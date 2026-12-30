! sigaction(sig, vec, ovec) (pdp/sys/sigaction.s): the kernel wants the address of the trampoline as an extra first !
! argument.  sigtramp calls the handler (address in r1) with signal number, code and pointer to the sigcontext on the !
! stack and returns through sigreturn.  Base only. !
sigaction_ module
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
X	_sigreturn	PR
X	_abort	PR
G	_sigaction	PR
E
_sigaction:
	pop	r1,@r15
	ld	r2,#sigtramp
	push	@r15,r2
	push	@r15,r1
	sc	#%1F
	pop	r1,@r15
	ld	@r15,r1
	jp	c,x_error
	ret
end _sigaction
G	sigtramp	PR
E
sigtramp:
	call	@r1
	ld	r2,r15
	inc	r2,#6
	push	@r15,r2
	call	_sigreturn
	call	_abort
	halt
end sigtramp
end sigaction_
