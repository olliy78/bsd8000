! C run-time start for profiling, "cc -p" (crt0.s with MCRT0 of pdp/csu): as crt0.s, but starts monstartup() over the !
! text behind this module and writes mon.out in exit().  mcount is in mcount.s, the rest in mon.c. !
mcrt0_ module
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
X	_main	PR
X	_etext	PR
X	_monstartup	PR
X	_monitor	PR
X	__cleanup	PR
X	__exit	PR
X	_strrchr	PR
X	_environ	W
G	start	PR
E
start:
	ld	r2,@r15
	ld	r3,r15
	inc	r3,#2
	ld	r4,r2
	add	r4,r4
	add	r4,r3
	inc	r4,#2
	ld	_environ,r4
	push	@r15,r4
	push	@r15,r3
	push	@r15,r2
	push	@r15,#_etext
	push	@r15,#l_eprol
	call	_monstartup
	inc	r15,#4
	pop	r2,@r15
	pop	r3,@r15
	pop	r4,@r15
	xor	r14,r14
	push	@r15,r4
	push	@r15,r3
	push	@r15,r2
	ld	r5,@r3
	test	r5
	jr	eq,l_named
	ld	___progname,r5
	push	@r15,#%2F
	push	@r15,r5
	call	_strrchr
	inc	r15,#4
	test	r2
	jr	eq,l_named
	inc	r2,#1
	ld	___progname,r2
l_named:
	call	_main
	inc	r15,#6
	push	@r15,r2
	call	_exit
	halt
end start
G	_exit	PR
E
_exit:
	push	@r15,#0
	call	_monitor		! monitor(0): write mon.out !
	call	__cleanup
	inc	r15,#2
	jp	__exit			! our return address stays: the status is its argument at 2(r15) !
end _exit
l_text	PR
E
l_eprol:
	ret
end l_text
$SECTION mcrt0_d
G
___progname	L
___progname:
I
WV	0
end mcrt0_
