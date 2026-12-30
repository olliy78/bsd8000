! C register save and restore for c1 (usr/src/lib/libc/pdp/crt/csv.s for the Z8001).  `call csv` is the first !
! instruction of a function: it saves r8 to r14 where the return address of the caller of csv stood and sets the frame !
! pointer, so that 0(r14) is the old r14, 2(r14) the return address, 4(r14) the first argument and r8 to r13 are at !
! -12(r14) to -2(r14).  cret restores them.  csv uses r1 and r5 only, cret r5 only: r2 and r3 (the result) are not touched. !
! r14 gets its new value with one instruction, so that a signal (and a longjmp out of its handler) sees either the !
! frame of the caller or the complete new one (doc/syscall.md, section 4). !
! r15 moves down before anything is stored below it, so that a signal frame never overwrites a saved register. !
csv_ module
$NONSEGMENTED
constant
	FP	:= r14
	SP	:= r15
	G	:= global
	I	:= internal
	PR	:= procedure
	E	:= entry
G	csv	PR
E
csv:
	ld	r1,@r15
	dec	r15,#12
	ldm	@r15,r8,#7
	ld	r5,r15
	inc	r5,#12
	ld	r14,r5
	jp	@r1
end csv
G	cret	PR
E
cret:
	ld	r5,r14
	ldm	r8,%FFF4(r5),#7
	ld	r15,r5
	inc	r15,#2
	ret
end cret
end csv_
