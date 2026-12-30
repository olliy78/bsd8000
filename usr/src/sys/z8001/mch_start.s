! BSD 8000: start of the kernel, in the place of sys/pdp/mch_start.s.  The boot program jumps    !
! here with the registers of machine/bootcon.h.  Sets up the program status area, the system    !
! stack segment, the u page of process 0, and calls main().  main() returns in process 1,       !
! which then runs icode in user mode.                                                           !
mch_start module
$NONSEGMENTED
#include <machine/memmap.h>
#include <machine/bootcon.h>
#include "assym.h"
constant
	X	:= external
	W	:= word
	B	:= byte
	I	:= internal
	G	:= global
	L	:= label
	E	:= entry
	PR	:= procedure
	WV	:= wval
X	_u	W
X	_main	PR
X	_setlevel0	PR
X	_bootfree	W
X	_bootpages	W
X	_bootdev	W
X	_bootupage	W
G	_start	PR
E
_start:
	di	vi
	di	nvi
	mset
! system stack segment 0: only the segmented mode sees that register !
	ldctl	r0,fcw
	ld	r1,r0
	set	r1,#15
	ldctl	fcw,r1
	ld	r14,#0
	ldctl	fcw,r0
	ld	r0,#0
	ldctl	psapseg,r0
	ldctl	psapoff,r0
	ld	r0,#%8800
	ldctl	refresh,r0
! the u page is random after power on: clear it before the stack is used !
	ld	r0,#MM_UAREA
	ld	r1,#0
	ld	@r0,r1
	ld	r6,#MM_UAREA
	ld	r7,#MM_UAREA+2
	ld	r1,#2047
	ldir	@r7,@r6,r1
	ld	r15,#%FFFE
	ld	_bootfree,r2
	ld	_bootpages,r3
	ld	_bootdev,r4
	ld	_bootupage,r5
! the boot program ran in page B of segment 0: forget that entry (table window, segment 64) !
	ldctl	r0,fcw
	ld	r1,r0
	set	r1,#15
	ldctl	fcw,r1
	ld	r6,#%4000
	ld	r7,#%B800
	ld	r2,#0
	ld	@rr6,r2
	ldctl	fcw,r0
! pattern in the lowest words of the stack: trap() and swtch() check it !
	ld	r0,#%A5A5
	ld	MM_KSTACK,r0
	ld	MM_KSTACK+2,r0
	ld	MM_KSTACK+4,r0
	ld	MM_KSTACK+6,r0
	ld	r0,#MM_KRETSTACK
	ld	_u+U_KOVSP,r0
	ld	r14,#0
	call	_main
! process 1: enter user mode at 0 of segment 1, where main() copied icode; level 0 !
	di	vi
	call	_setlevel0
	ld	r0,#0
	ldctl	nspoff,r0
	ld	r15,#%FFFE
	push	@r15,#0
	push	@r15,#%0100
	push	@r15,#%1800
	push	@r15,#0
	ld	r0,#0
	ld	r1,#0
	ldl	rr2,#0
	ldl	rr4,#0
	ldl	rr6,#0
	ldl	rr8,#0
	ldl	rr10,#0
	ldl	rr12,#0
	ld	r14,#0
	ldps	upsw
ulab:
	iret
end _start
$SECTION mch_start_d
I
upsw	L
upsw:
WV %C000;WV ulab
! icode: execv("/etc/init", argv), exit; copied to 0 of the user by main() !
G
_icode	L
_icode:
! The assembler takes no differences of labels here: the offsets from _icode are numbers, and     !
! tests/test_kernel_start.py decodes them.                                                        !
! push @r15,#argv (001E); push @r15,#path (000E); dec r15,#2 (return address); sc #11; sc #1 !
WV %0DF9;WV %001E
WV %0DF9;WV %000E
WV %ABF1
WV %7F0B
WV %7F01
! 000E "/etc/init", 0018 the flags of init "00000" !
WV %2F65;WV %7463;WV %2F69;WV %6E69;WV %7400
WV %3030;WV %3030;WV %3000
! 001E argv: "init", flags, 0 !
WV %0013;WV %0018;WV %0000
G
_szicode	L
_szicode:
WV %0024
$SDEFAULT
end mch_start
