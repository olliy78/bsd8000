! Run time of the programs with overlays (ld -Z .. -Y; E830, E831).  Method of MUTOS-plus (mutos-plus/userspace/ovl) !
! with the interface of 2.11BSD (lib/libc/pdp/crt/csv.s): ld makes a thunk in the base for every function of an overlay !
! that is called from outside or by address, !
! 	_f:	push @r15,#~f		(the function; the address is an immediate, text cannot be read as data) !
! 		jp ovhndlr<k>		(k = overlay, 1 to f) !
! The return address and the number of the overlay that was mapped go into a side table, not into the stack frame: !
! arguments, csv and cret stay as they are.  The kernel holds the current number; `sc #%FF` maps the overlay in r0 !
! (0 to 15) and returns the previous one in r0, all other registers unchanged.  No number is kept in user space, so a !
! signal at any instruction is safe: the kernel saves and restores the mapping in the signal frame.  ovret does not !
! switch back when nothing was mapped or the wanted overlay is mapped already. !
!  !
! Side table ovtab, 128 entries of 8 bytes: key (= S, the stack address of the return address; 0 = free), k (overlay !
! called), return address, c (mapped at entry).  ovtop is one past the newest entry.  Key and k are published by one !
! ldl; an entry is found by its key, so a handler may take and release the same slot at any time.  longjmp frees the !
! entries made after its setjmp (gen/ovfix.s).  ovtop (gen/ovtop.s) is one past the newest entry, 0 until the first !
! thunk. !
ovh_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	X	:= external
	E	:= entry
	I	:= internal
	PR	:= procedure
	L	:= label
	W	:= word
	WV	:= wval
	BV	:= bval
X	ovtop	W
X	ovbase	W
X	_write	PR
X	_getpid	PR
X	_kill	PR
X	__exit	PR;
G	ovhndlr1	PR
E
ovhndlr1:
	push	@r15,#1
	jp	ovcom
end ovhndlr1
G	ovhndlr2	PR
E
ovhndlr2:
	push	@r15,#2
	jp	ovcom
end ovhndlr2
G	ovhndlr3	PR
E
ovhndlr3:
	push	@r15,#3
	jp	ovcom
end ovhndlr3
G	ovhndlr4	PR
E
ovhndlr4:
	push	@r15,#4
	jp	ovcom
end ovhndlr4
G	ovhndlr5	PR
E
ovhndlr5:
	push	@r15,#5
	jp	ovcom
end ovhndlr5
G	ovhndlr6	PR
E
ovhndlr6:
	push	@r15,#6
	jp	ovcom
end ovhndlr6
G	ovhndlr7	PR
E
ovhndlr7:
	push	@r15,#7
	jp	ovcom
end ovhndlr7
G	ovhndlr8	PR
E
ovhndlr8:
	push	@r15,#8
	jp	ovcom
end ovhndlr8
G	ovhndlr9	PR
E
ovhndlr9:
	push	@r15,#9
	jp	ovcom
end ovhndlr9
G	ovhndlra	PR
E
ovhndlra:
	push	@r15,#10
	jp	ovcom
end ovhndlra
G	ovhndlrb	PR
E
ovhndlrb:
	push	@r15,#11
	jp	ovcom
end ovhndlrb
G	ovhndlrc	PR
E
ovhndlrc:
	push	@r15,#12
	jp	ovcom
end ovhndlrc
G	ovhndlrd	PR
E
ovhndlrd:
	push	@r15,#13
	jp	ovcom
end ovhndlrd
G	ovhndlre	PR
E
ovhndlre:
	push	@r15,#14
	jp	ovcom
end ovhndlre
G	ovhndlrf	PR
E
ovhndlrf:
	push	@r15,#15
	jp	ovcom
end ovhndlrf
! stack here: k, function, return address of the caller (at S), arguments !
I	ovcom	PR
E
ovcom:
	sub	r15,#8
	ldm	@r15,r0,#4
	ld	r1,ovtop
	test	r1
	jr	ne,ov1
	ld	r1,#ovtab
	ld	ovbase,r1
ov1:
	cp	r1,#ovtab+%400
	jp	uge,ovfail
	test	@r1
	jr	eq,ov2
	inc	r1,#8
	jr	ov1
ov2:
	ld	r2,r15
	add	r2,#12
	ld	r3,%8(r15)
	ldl	@r1,rr2
	ld	r2,r1
	inc	r2,#8
	ld	ovtop,r2
	ld	r2,%C(r15)
	ld	%4(r1),r2
	ld	r2,#ovret
	ld	%C(r15),r2
	ld	r0,r3
	sc	#%FF
	ld	%6(r1),r0
	ldm	r0,@r15,#4
	inc	r15,#10
	ret
end ovcom
! the function has returned here; r2 and r3 (and rr2) hold its result !
I	ovret	PR
E
ovret:
	sub	r15,#10
	ldm	@r15,r0,#4
	ld	r2,r15
	inc	r2,#8
	ld	r1,ovtop
ov3:
	dec	r1,#8
	cp	r1,#ovtab
	jp	ult,ovfail
	cp	r2,@r1
	jr	ne,ov3
	ld	r3,%4(r1)
	ld	%8(r15),r3
	ld	r3,%2(r1)
	ld	r0,%6(r1)
	clr	@r1
	ld	ovtop,r1
	test	r0
	jr	eq,ov4
	cp	r0,r3
	jr	eq,ov4
	sc	#%FF
ov4:
	ldm	r0,@r15,#4
	inc	r15,#8
	ret
end ovret
! more than 128 nested calls through thunks: message, SIGIOT, exit !
I	ovfail	PR
E
ovfail:
	push	@r15,#23
	push	@r15,#ovmsg
	push	@r15,#2
	call	_write
	inc	r15,#6
	call	_getpid
	push	@r15,#6
	push	@r15,r2
	call	_kill
	inc	r15,#4
	push	@r15,#1
	call	__exit
end ovfail
$SECTION BSS_B
G
ovtab	L
ovtab:
I
$REL	$+%400
$SDEFAULT
$SECTION ovd_d
I
ovmsg	L
ovmsg:
I
BV %6F;BV %76;BV %65;BV %72;BV %6C;BV %61;BV %79;BV %20;BV %73;BV %74;BV %61;BV %63;BV %6B;BV %20;BV %6F;BV %76;BV %65;BV %72;BV %66;BV %6C;BV %6F;BV %77;BV %0A
end ovh_
