! setjmp and longjmp for programs with overlays on the MUTOS seed libc (temporary until the libc of 2.11BSD, plan M1.6, !
! whose setjmp/longjmp has to do the same).  Link it in the base, before the libraries.  From MUTOS-plus !
! (userspace/ovl): jmp_buf is r14, r15, return address.  longjmp frees the entries of the side table (gen/ovhndlr.s) !
! that are deeper than the frame of the setjmp caller, maps the overlay of the innermost one that is left and takes !
! r8 to r13 from the frames while r15 is still deep. !
ovj_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	X	:= external
	E	:= entry
	I	:= internal
	PR	:= procedure
	W	:= word
X	csv	PR
X	ovtab	W
X	ovtop	W;
G	_setjmp	PR
E
_setjmp:
	ld	r1,%2(r15)
	inc	r1,#6
	push	@r1,@r15
	push	@r1,r15
	push	@r1,r14
	xor	r2,r2
	ret
end _setjmp
G	_longjmp	PR
E
_longjmp:
	ld	r1,%2(r15)
	ld	r2,@r1
	ld	r1,#ovtab
	xor	r3,r3
	ld	r4,#%FFFF
	ld	r5,#ovtab
lj1:
	ld	r0,@r1
	test	r0
	jr	eq,lj4
	cp	r0,r2
	jr	uge,lj2
	clr	@r1
	jr	lj4
lj2:
	cp	r0,r4
	jr	uge,lj3
	ld	r4,r0
	ld	r3,%2(r1)
lj3:
	ld	r5,r1
	inc	r5,#8
lj4:
	inc	r1,#8
	cp	r1,#ovtab+%400
	jr	ult,lj1
	ld	ovtop,r5
	test	r3
	jr	eq,lj5
	ld	r0,r3
	sc	#%FF
lj5:
	call	csv
	ldm	r1,%4(r14),#2
	test	r2
	jr	ne,lj6
	ldk	r2,#1
lj6:
	ld	r0,@r14
	cp	r0,@r1
	jr	eq,lj7
	ld	r14,r0
	test	r0
	jr	ne,lj6
	pop	r14,@r1
	pop	r15,@r1
	pop	@r15,@r1
	ret
lj7:
	ldm	r8,%FFF4(r14),#6
	ld	r3,%4(r1)
	ld	r4,%2(r1)
	ld	r14,@r1
	ld	r15,r4
	inc	r15,#2
	jp	@r3
end _longjmp
end ovj_
