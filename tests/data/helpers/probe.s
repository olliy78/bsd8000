! probe(fn, w0, w1, w2, w3, out): call fn with the four words as arguments, with known values in r8 to r14 and !
! garbage in r0 to r6 (r7 = fn).  out[0], out[1] = r2, r3 after the call; out[4] = a bit for every register of !
! r8 to r13 (0 to 5), r14 (6) and r15 (7) that did not survive. !
probe_ module
$NONSEGMENTED
constant
	SP	:= r15
	G	:= global
	E	:= entry
	I	:= internal
	PR	:= procedure
	W	:= word
	WV	:= wval
	L	:= label
G	_probe	PR
E
_probe:
	sub	r15,#14
	ldm	@r15,r8,#7
	ld	r0,%10(r15)
	ld	pfn,r0
	ld	r0,%1A(r15)
	ld	pout,r0
	ldm	r0,%12(r15),#4
	push	@r15,r3
	push	@r15,r2
	push	@r15,r1
	push	@r15,r0
	ld	psp,r15
	ld	r8,#%1111
	ld	r9,#%2222
	ld	r10,#%3333
	ld	r11,#%4444
	ld	r12,#%5555
	ld	r13,#%6666
	ld	r14,#%7777
	ld	r0,#%DEAD
	ld	r1,#%BEEF
	ld	r2,#%A5A5
	ld	r3,#%5A5A
	ld	r4,#%C3C3
	ld	r5,#%3C3C
	ld	r6,#%9999
	ld	r7,pfn
	call	@r7
	xor	r0,r0
	cp	r8,#%1111
	jr	eq,p1
	set	r0,#0
p1:
	cp	r9,#%2222
	jr	eq,p2
	set	r0,#1
p2:
	cp	r10,#%3333
	jr	eq,p3
	set	r0,#2
p3:
	cp	r11,#%4444
	jr	eq,p4
	set	r0,#3
p4:
	cp	r12,#%5555
	jr	eq,p5
	set	r0,#4
p5:
	cp	r13,#%6666
	jr	eq,p6
	set	r0,#5
p6:
	cp	r14,#%7777
	jr	eq,p7
	set	r0,#6
p7:
	cp	r15,psp
	jr	eq,p8
	set	r0,#7
	ld	r15,psp
p8:
	inc	r15,#8
	ld	r1,pout
	ld	@r1,r2
	ld	%2(r1),r3
	ld	%8(r1),r0
	ldm	r8,@r15,#7
	add	r15,#14
	ret
end _probe
$SECTION prb_d
G
pfn	L
pfn:
I
WV	%0
G
pout	L
pout:
I
WV	%0
G
psp	L
psp:
I
WV	%0
end probe_
