! mcount (pdp/csu/mcount.s) for the Z8001.  A function compiled with "cc -p" calls it behind csv with r2 = address of a !
! word of BSS of its own, 0 at first.  The first call takes the next struct cnt {pc; long ncall} of monitor()'s buffer, !
! with the return address as pc, and leaves the address of ncall in the word; every call counts ncall up.  Uses r2 to !
! r5. !
mcount_ module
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
X	__cntbas	W
X	__cntend	W
X	__mcntov	PR
X	curbrk	W
X	minbrk	W
G	mcount	PR
E
mcount:
	ld	r3,__cntbas
	test	r3
	jr	eq,l_done		! no buffer yet !
	ld	r3,@r2
	test	r3
	jr	ne,l_count
	ld	r3,__cntbas
	cp	r3,__cntend
	jp	uge,__mcntov		! no struct cnt left: say so !
	ld	r4,@r15
	ld	@r3,r4
	inc	r3,#2
	ld	@r2,r3
	ld	r4,r3
	inc	r4,#4
	ld	__cntbas,r4
l_count:
	ld	r4,%2(r3)
	add	r4,#1
	ld	%2(r3),r4
	ld	r4,@r3
	ld	r5,#0
	adc	r4,r5
	ld	@r3,r4
l_done:
	ret
end mcount
G	__setmin	PR
E
__setmin:
	ld	r2,curbrk
	ld	minbrk,r2
	ret
end __setmin
end mcount_
