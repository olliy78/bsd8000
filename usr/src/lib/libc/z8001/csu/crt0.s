! C run-time start (lib/libc/pdp/csu/crt0.s for the Z8001).  execve leaves at r15: argc, argv[], 0, envp[], 0, the !
! strings.  Sets environ and __progname (the last component of argv[0]; in data of the first object, so at address 0 of !
! a program with separate I and D), clears r14 (the end of the frame chain for longjmp) and calls main(argc, argv, !
! envp) and exit.  mcount and moncontrol of a program without mcrt0 do nothing. !
crt0_ module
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
X	_exit	PR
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
G	mcount	PR
E
mcount:
	ret
end mcount
G	_moncontrol	PR
E
_moncontrol:
	ret
end _moncontrol
$SECTION crt0_d
G
___progname	L
___progname:
I
WV	0
end crt0_
