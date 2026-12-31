! BSD 8000: the writes of the mapper and the moves through it, in the place of the KISA/KDSA code of !
! sys/pdp/mch_xxx.s, mch_click.s and mch_copy.s (doc/memory.md).  All of it is in the base.        !
!                                                                                                  !
! The table of the mapper of segment s is the window segment 64+s: the data entry of page p at    !
! p * 1000H, the instruction entry 800H behind it.  A word is frame << 8 | X W V, page bits 8     !
! and 9 in bits 3 and 4.  The copy windows are page 0 of the segments 3 (source) and 4.           !
!                                                                                                  !
! What a window shows is kept in a variable (cur5, curu, ushadow); variable and mapper are written !
! together with the interrupts off, and nothing is written that would not change.                  !
mch_map module
$NONSEGMENTED
#include <machine/memmap.h>
#include "assym.h"
constant
	X	:= external
	W	:= word
	I	:= internal
	G	:= global
	L	:= label
	E	:= entry
	PR	:= procedure
	WV	:= wval
	EFAULT	:= 14
	ENOENT	:= 2
X	_u	W
X	_cpulvl	W
X	_upclick	W
! tblput(seg, offset, word): one word of the table, without a variable (startup) !
G	_tblput	PR
E
_tblput:
	ld	r2,%2(r15)
	add	r2,#64
	sll	r2,#8
	ld	r3,%4(r15)
	ld	r1,%6(r15)
	ldctl	r0,fcw
	ldctl	r4,fcw
	set	r4,#15
	ldctl	fcw,r4
	ld	@rr2,r1
	ldctl	fcw,r0
	ret
end _tblput
! setwin5(word0, word1, desc, addr): the pages B and C of the segments 0, 5, 6 and 7 !
G	_setwin5	PR
E
_setwin5:
	ldctl	r0,fcw
	di	vi
	ld	r1,%2(r15)
	ld	r2,%4(r15)
	ld	r3,%6(r15)
	ld	_cur5+4,r3
	ld	r3,%8(r15)
	ld	_cur5+6,r3
	cp	r1,_cur5
	jr	ne,sw1
	cp	r2,_cur5+2
	jr	eq,sw9
sw1:
	ld	_cur5,r1
	ld	_cur5+2,r2
	ldctl	r4,fcw
	set	r4,#15
	ld	r6,#%4000
	ld	r7,#%B000
	ld	r3,#%C000
	ldctl	fcw,r4
	ld	@rr6,r1
	ld	r7,r3
	ld	@rr6,r2
	ld	r6,#%4500
sw2:
	ld	r7,#%B000
	ld	@rr6,r1
	ld	r7,r3
	ld	@rr6,r2
	add	r6,#%100
	cp	r6,#%4800
	jr	ult,sw2
sw9:
	ldctl	fcw,r0
	ret
end _setwin5
! setwinu(word): the page D of the segments 0, 5, 6 and 7 !
G	_setwinu	PR
E
_setwinu:
	ldctl	r0,fcw
	di	vi
	ld	r1,%2(r15)
	cp	r1,_curu
	jr	eq,su9
	ld	_curu,r1
	ldctl	r4,fcw
	set	r4,#15
	ld	r6,#%4000
	ld	r7,#%D000
	ldctl	fcw,r4
	ld	@rr6,r1
	ld	r6,#%4500
	ld	@rr6,r1
	ld	r6,#%4600
	ld	@rr6,r1
	ld	r6,#%4700
	ld	@rr6,r1
su9:
	ldctl	fcw,r0
	ret
end _setwinu
! setuser(index, word): a mapper word of the running process, index 0 to 15 instruction, 16 to 31 !
! data: kept in the u page and written to segment 1                                              !
G	_setuser	PR
E
_setuser:
	ld	r1,%2(r15)
	ld	r2,%4(r15)
	push	@r15,r8
	push	@r15,r10
	push	@r15,r11
	ldctl	r0,fcw
	di	vi
	call	suser
	ldctl	fcw,r0
	pop	r11,@r15
	pop	r10,@r15
	pop	r8,@r15
	ret
end _setuser
! r1 index, r2 word; interrupts off.  Changes r1, r2, r4, r8, r10, r11 !
G	suser	PR
E
suser:
	ld	r4,r1
	sll	r4,#1
	ld	MM_UMAPPER(r4),r2
	cp	r2,_ushadow(r4)
	ret	eq
	ld	_ushadow(r4),r2
	ld	r4,r1
	and	r4,#15
	sll	r4,#12
	bit	r1,#4
	jr	nz,sud
	set	r4,#11
sud:
	ld	r11,r4
	ld	r10,#%4100
	ldctl	r8,fcw
	set	r8,#15
	ldctl	fcw,r8
	ld	@rr10,r2
	res	r8,#15
	ldctl	fcw,r8
	ret
end suser
! wcopy(word, offset, kaddr, n, dir): n bytes (> 0) between the page `word' at offset and the     !
! kernel address kaddr; dir 0: into the kernel                                                    !
G	_wcopy	PR
E
_wcopy:
	push	@r15,r8
	ldctl	r0,fcw
	di	vi
	ldctl	r3,fcw
	set	r3,#15
	ld	r2,%4(r15)
	ld	r1,%A(r15)
	test	%C(r15)
	jr	nz,wc1
	ld	r4,#%0300
	ld	r5,%6(r15)
	ld	r6,#0
	ld	r7,%8(r15)
	ldctl	fcw,r3
	ld	r3,#%4300
	jr	wc2
wc1:
	ld	r4,#0
	ld	r5,%8(r15)
	ld	r6,#%0400
	ld	r7,%6(r15)
	ldctl	fcw,r3
	ld	r3,#%4400
wc2:
! rr2 is the table entry of page 0 of the window: offset 0 !
	ld	r8,r2
	ld	r2,r3
	ld	r3,#0
	ld	@rr2,r8
	ld	r3,r1
	or	r3,r5
	or	r3,r7
	bit	r3,#0
	jr	nz,wcb
	srl	r1,#1
	ldir	@rr6,@rr4,r1
	jr	wc9
wcb:
	ldirb	@rr6,@rr4,r1
wc9:
	ldctl	fcw,r0
	pop	r8,@r15
	ret
end _wcopy
! pcopy(word1, offset1, word2, offset2, n): n bytes (> 0, even, at even offsets) from one page to !
! the other                                                                                       !
G	_pcopy	PR
E
_pcopy:
	ldctl	r0,fcw
	di	vi
	ld	r1,%2(r15)
	ld	r5,%4(r15)
	ld	r2,%6(r15)
	ld	r7,%8(r15)
	ld	r3,%A(r15)
	ldctl	r4,fcw
	set	r4,#15
	ldctl	fcw,r4
	ld	r6,#%4300
	ld	r4,r7
	ld	r7,#0
	ld	@rr6,r1
	ld	r6,#%4400
	ld	@rr6,r2
	ld	r7,r4
	ld	r4,#%0300
	ld	r6,#%0400
	srl	r3,#1
	ldir	@rr6,@rr4,r3
	ldctl	fcw,r0
	ret
end _pcopy
! pclear(word, offset, n): n bytes (> 0, even) of a page !
G	_pclear	PR
E
_pclear:
	ldctl	r0,fcw
	di	vi
	ld	r1,%2(r15)
	ld	r5,%4(r15)
	ld	r3,%6(r15)
	ldctl	r4,fcw
	set	r4,#15
	ldctl	fcw,r4
	ld	r6,#%4400
	ld	r7,#0
	ld	@rr6,r1
	ld	r4,#%0400
	ld	@rr4,#0
	srl	r3,#1
	dec	r3,#1
	jr	eq,pc9
	ld	r6,r4
	ld	r7,r5
	inc	r7,#2
	ldir	@rr6,@rr4,r3
pc9:
	ldctl	fcw,r0
	ret
end _pclear
! umove(dseg, dst, sseg, src, n): n bytes (> 0) between the segments 0 (kernel) and 1 (user);     !
! dseg and sseg are 0 or 0100H.  0, or EFAULT when the mapper refused an access.                  !
G	_umove	PR
E
_umove:
	ld	r0,_u+U_NOFAULT
	push	@r15,r0
	ld	_u+U_NOFAULT,#umbad
	ld	r6,%4(r15)
	ld	r7,%6(r15)
	ld	r4,%8(r15)
	ld	r5,%A(r15)
	ld	r1,%C(r15)
	ldctl	r0,fcw
	ld	r2,r0
	set	r2,#15
	ldctl	fcw,r2
	ld	r3,r1
	or	r3,r5
	or	r3,r7
	bit	r3,#0
	jr	nz,umb
	srl	r1,#1
	ldir	@rr6,@rr4,r1
	jr	umok
umb:
	ldirb	@rr6,@rr4,r1
umok:
	ld	r2,#0
umout:
	ldctl	fcw,r0
	pop	r0,@r15
	ld	_u+U_NOFAULT,r0
	ret
umbad:
	ld	r2,#EFAULT
	jr	umout
end _umove
! ustr(dseg, dst, sseg, src, maxlen, &len): bytes up to and with the first 0, at most maxlen.     !
! 0, ENOENT when there is no 0 in them, EFAULT; *len (kernel, may be 0) gets the bytes copied.    !
G	_ustr	PR
E
_ustr:
	ld	r0,_u+U_NOFAULT
	push	@r15,r0
	ld	_u+U_NOFAULT,#usbad
	ld	r6,%4(r15)
	ld	r7,%6(r15)
	ld	r4,%8(r15)
	ld	r5,%A(r15)
	ld	r1,%C(r15)
	ld	r3,#0
	ldctl	r0,fcw
	ld	r2,r0
	set	r2,#15
	ldctl	fcw,r2
usl:
	test	r1
	jr	eq,uslong
	ldb	rl2,@rr4
	ldb	@rr6,rl2
	inc	r5,#1
	inc	r7,#1
	inc	r3,#1
	dec	r1,#1
	testb	rl2
	jr	nz,usl
	ld	r2,#0
	jr	usout
uslong:
	ld	r2,#ENOENT
usout:
	ldctl	fcw,r0
	pop	r0,@r15
	ld	_u+U_NOFAULT,r0
	ld	r1,%C(r15)
	test	r1
	ret	eq
	ld	@r1,r3
	ret
usbad:
	ld	r2,#EFAULT
	jr	usout
end _ustr
! resume(u, env), longjmp(u, env): as sys/pdp/mch_xxx.s.  The u page at click u becomes the u     !
! page of the kernel segments, and the setjmp(env) of its process returns 1, at level 0.  No     !
! stack is used after the change.                                                                !
G	_longjmp	PR
E
_longjmp:
	jp	_resume
end _longjmp
G	_resume	PR
E
_resume:
	ld	r2,%2(r15)
	ld	r1,%4(r15)
	di	vi
	ldctl	r0,fcw
	ld	_upclick,r2
	srl	r2,#6
	ld	r3,r2
	sll	r2,#8
	and	r3,#%300
	srl	r3,#5
	or	r2,r3
	or	r2,#3
	ldctl	r4,fcw
	set	r4,#15
	ld	r6,#%4000
	ld	r7,#%F000
	ldctl	fcw,r4
	ld	@rr6,r2
	ld	r6,#%4500
	ld	@rr6,r2
	ld	r6,#%4600
	ld	@rr6,r2
	ld	r6,#%4700
	ld	@rr6,r2
	ldctl	fcw,r0
! the label: pc, r8 to r15, segment and depth of the return stack !
	ld	r7,@r1
	inc	r1,#2
	ldm	r8,@r1,#8
	add	r1,#16
	ld	r2,@r1
	ld	r3,r2
	and	r3,#%FF
	sll	r3,#2
	add	r3,#MM_KRETSTACK
	ld	_u+U_KOVSP,r3
	and	r2,#%7F00
	inc	r15,#2		! the return address of setjmp !
	ld	_cpulvl,#0
	ld	r1,#%C0
	out	%0080,r1
	ld	r6,r0
	set	r6,#15
	ld	r4,r2
	ld	r5,#rs1
	ldctl	fcw,r6
	jp	@r4
rs1:
	ldctl	fcw,r0
	ei	vi
	ldk	r2,#1
	jp	@r7
end _resume
$SECTION mch_map_d
G
_cur5	L
_cur5:
WV %FFFF;WV %FFFF;WV 0;WV 0
G
_curu	L
_curu:
WV %FFFF
G
_ushadow	L
_ushadow:
WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF
WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF
WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF
WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF;WV %FFFF
$SDEFAULT
end mch_map
