! BSD 8000: the boot program (doc/design.md, "Start"; doc/kernel_build.md).  M8KBOOT loads it to !
! physical 0 and releases the U8001, which starts from the reset vector at its beginning.  It    !
! moves itself above the data of the kernel, checks that a mapper is there, moves the data of    !
! the kernel from the staging place to 0, clears BSS, fills the mapper and jumps to `start'.     !
! The kernel comes from /unix of the root disk (load.c, linked behind this module), unless it is !
! in memory already (machine/bootcon.h).  load.c runs at the link address, where M8KBOOT put it. !
!                                                                                               !
! Up to the move the code runs at its link address 0, afterwards at BC_HOME: from then on the    !
! addresses of data are the link address plus BC_HOME (ldar of this assembler is wrong for a    !
! forward reference).                                                                          !
boot module
$NONSEGMENTED
#include <machine/memmap.h>
#include <machine/bootcon.h>
constant
	MB_M8KC := 768
	X	:= external
	W	:= word
	I	:= internal
	G	:= global
	L	:= label
	E	:= entry
	PR	:= procedure
	WV	:= wval
	nomapln := 29
	nokernln := 29
X	_load	PR
X	_edata	PR
X	_end	PR
G	_pcopy	L
G	_pulse	L
G	_stop	L
I
start	PR
E
start:
! the reset vector: FCW system, not segmented, no interrupts; PC = boot0 !
WV %0000;WV %4000;WV %0000;WV boot0
! the identification of a mutos-plus kernel at 023E: without it M8KBOOT starts no system whose !
! root is on a GIDE drive (capability 4).  "MUTOS-PLUS BSD8000 4"                              !
$REL $+566
WV %4D55;WV %544F;WV %532D;WV %504C;WV %5553;WV %2042;WV %5344;WV %3830;WV %3030;WV %2034;WV %0000
boot0:
	ld	r0,#BC_LATCH
	out	%0080,r0
! MO active: without it the U880 never gets the memory back (it answers /TRQ8 only through !
! TREN = MO and the bus request); it needs the memory to fetch each message               !
	mset
	ld	r0,#%8800
	ldctl	refresh,r0
	ld	r2,#0
	ld	r3,#BC_HOME
	ld	r4,#2048
	ldir	@r3,@r2,r4
	ld	r2,#moved
	add	r2,#BC_HOME
	jp	@r2
moved:
! the system stack segment is 0 (only used here in the segmented mode, never) !
	ld	r15,#%EB00
	ldctl	r10,fcw
	ld	r11,r10
	set	r11,#15
! is there a mapper?  Without it segment 64 is segment 0 again !
	ld	r2,#scratch
	add	r2,#BC_HOME
	ld	r3,@r2
	ld	r4,r3
	com	r4
	ld	r8,#%4000
	ld	r9,r2
	ldctl	fcw,r11
	ld	@rr8,r4
	ldctl	fcw,r10
	ld	r5,@r2
	cp	r5,r3
	jr	eq,havemap
	ld	@r2,r3
	ld	r2,#nomap
	add	r2,#BC_HOME
	ld	r3,#nomapln
	calr	fail
havemap:
! is the kernel in memory already?  Else load.c reads it, at the link address !
	ld	r0,BC_MARK
	cp	r0,#BC_MARKVAL
	jr	ne,fromdisk
	ld	r0,BC_HEADER
	cp	r0,#%E831
	jr	ne,fromdisk
	ld	BC_MARK,#0
	ld	BC_BOOTDEV,#0
	jr	loaded
fromdisk:
	jp	disk
! here at the link address: clear the BSS of the boot program, read the kernel, go back !
disk:
	ld	r2,#_edata
	ld	r3,#_end
	sub	r3,r2
	inc	r3,#1
	srl	r3,#1
bssl:
	test	r3
	jr	eq,bssdone
	ld	@r2,#0
	inc	r2,#2
	dec	r3,#1
	jr	bssl
bssdone:
	ld	r14,#0
	call	_load
	ld	BC_BOOTDEV,r2
	ld	r2,#loaded
	add	r2,#BC_HOME
	jp	@r2
loaded:
! the registers that load.c has changed !
	ldctl	r10,fcw
	ld	r11,r10
	set	r11,#15
! the header of the kernel !
	ld	r0,BC_HEADER
	cp	r0,#%E831
	jr	eq,havekern
	ld	r2,#nokern
	add	r2,#BC_HOME
	ld	r3,#nokernln
	calr	fail
havekern:
! pages: r6 base, r7 overlay 1, r8 overlay 2, r9 overlay 3 !
	ld	r6,BC_HEADER+2
	srl	r6,#12
	ld	r7,BC_HEADER+18
	srl	r7,#12
	ld	r8,BC_HEADER+20
	srl	r8,#12
	ld	r9,BC_HEADER+22
	srl	r9,#12
! r12: the staging page, behind the text !
	ld	r12,#BC_TEXTPAGE
	add	r12,r6
	add	r12,r7
	add	r12,r8
	add	r12,r9
! the entry of the kernel: the reset PC of its program status area, physical 10006 !
	ld	r2,#%0100
	ld	r3,#6
	ldctl	fcw,r11
	ld	r13,@rr2
	ldctl	fcw,r10
! move the data, one page at a time: r1 words still to move !
	ld	r1,BC_HEADER+4
	inc	r1,#1
	srl	r1,#1
	ld	r2,r12
	ld	r5,#0
copy:
	test	r1
	jr	eq,copied
	ld	r4,#2048
	cp	r4,r1
	jr	ule,copy1
	ld	r4,r1
copy1:
	sub	r1,r4
! source: segment = page / 16, offset = (page mod 16) * 4096 !
	ld	r6,r2
	sll	r6,#4
	and	r6,#%7F00
	ld	r7,r2
	sll	r7,#12
	ld	r8,#0
	ld	r9,r5
	ldctl	fcw,r11
	ldir	@rr8,@rr6,r4
	ldctl	fcw,r10
	ld	r5,r9
	inc	r2,#1
	jr	copy
copied:
! BSS and the rest of the data pages up to the window: clear !
	ld	r2,BC_HEADER+4
	ld	r3,#BC_BSSEND
	sub	r3,r2
	srl	r3,#1
	ld	r4,#0
	ld	@r2,r4
	dec	r3,#1
	ld	r5,r2
	inc	r5,#2
	ldir	@r5,@r2,r3
! the table of M8KBOOT, for the disk driver: MB_M8KC in the data of the kernel !
	ld	r2,#BC_M8KC
	ld	r3,#MB_M8KC
	ld	r4,#20
	ldir	@r3,@r2,r4
! the mapper: all 512 entries of context 0 are written, as the SRAM is random after power on.    !
! r6 pages of the base, r7 to r9 of the overlays (again), r12 the u page                          !
	ld	r6,BC_HEADER+2
	srl	r6,#12
	ld	r7,BC_HEADER+18
	srl	r7,#12
	ld	r8,BC_HEADER+20
	srl	r8,#12
	ld	r9,BC_HEADER+22
	srl	r9,#12
! r1 segment, r2 page; r3 offset of the entry, r4 entry !
	ld	r1,#0
segl:
	ld	r2,#0
pagel:
! the instruction entry (offset page * 4096 + 2048) !
	ld	r4,#0
	cp	r1,#0
	jr	ne,iover
	cp	r2,#11
	jr	ne,ibase
	ld	r4,#%0B01
	jr	iput
ibase:
	cp	r2,r6
	jr	uge,iput
	jr	ishare
iover:
	cp	r1,#MM_OVSEG1
	jr	ult,iput
	cp	r1,#MM_OVSEG1+2
	jr	ugt,iput
	cp	r2,r6
	jr	uge,ovl
ishare:
! the base text, the same in the segments 0, 5, 6 and 7 !
	ld	r4,#BC_TEXTPAGE
	add	r4,r2
	jr	ival
ovl:
! r3: page in the overlay; r4: its first physical page; r5: its size !
	ld	r3,r2
	sub	r3,r6
	ld	r4,#BC_TEXTPAGE
	add	r4,r6
	ld	r5,r7
	cp	r1,#MM_OVSEG1
	jr	eq,ovsize
	add	r4,r7
	ld	r5,r8
	cp	r1,#MM_OVSEG1+1
	jr	eq,ovsize
	add	r4,r8
	ld	r5,r9
ovsize:
	cp	r3,r5
	jr	uge,inone
	add	r4,r3
ival:
	sll	r4,#8
	or	r4,#PT_V
	jr	iput
inone:
	ld	r4,#0
iput:
	ld	r3,r2
	sll	r3,#12
	set	r3,#11
	calr	entry_
! the data entry (offset page * 4096) !
	ld	r4,#0
	cp	r1,#0
	jr	eq,dkern0
	cp	r1,#MM_OVSEG1
	jr	ult,dput
	cp	r1,#MM_OVSEG1+2
	jr	ugt,dput
dkern:
	cp	r2,#15
	jr	eq,dupage
	cp	r2,#BC_DATAPAGES
	jr	uge,dput
dsame:
	ld	r4,r2
	jr	dval
dkern0:
! for the time of the boot program the pages B to E of segment 0 are its own memory !
	cp	r2,#15
	jr	eq,dupage
	jr	dsame
dupage:
	ld	r4,r12
dval:
	sll	r4,#8
	or	r4,#PT_V+PT_W
dput:
	ld	r3,r2
	sll	r3,#12
	calr	entry_
	inc	r2,#1
	cp	r2,#16
	jr	ne,pagel
	inc	r1,#1
	cp	r1,#16
	jr	ne,segl
! the window to probe the size of memory: data page 0 of segment 3 = physical page 10B (the      !
! page bits 8 and 9 are bits 3 and 4 of the protection), which in 1 MB is page 0B again          !
	ld	r1,#3
	ld	r3,#0
	ld	r4,#%0B0B
	calr	entry_
	ld	r0,#BC_MAPON
	WV %3B07;WV %0000
! write through the window, read the same place of page 0B: in 1 MB they are one !
	ld	r2,#scratch
	add	r2,#BC_HOME
	ld	r3,r2
	and	r3,#%0FFF
	ld	r4,#0
	ld	@r2,r4
	ld	r5,#%5AA5
	ld	r6,#%0300
	ld	r7,r3
	ldctl	fcw,r11
	ld	@rr6,r5
	ldctl	fcw,r10
	ld	r7,#256
	cp	r5,@r2
	jr	eq,sized
	ld	r7,#1024
sized:
! the boot device, while the header area is still mapped !
	ld	r8,BC_BOOTDEV
! the window goes away, and the boot program's own data pages: only the kernel stays !
	ld	r1,#3
	ld	r3,#0
	ld	r4,#0
	calr	entry_
! the data entries of the pages B to E of segment 0 (the last one holds the stack: no calls) !
	ld	r2,#%4000
	ld	r3,#%B000
	ld	r4,#0
	ldctl	fcw,r11
	ld	@rr2,r4
	ldctl	fcw,r10
	ld	r3,#%C000
	ldctl	fcw,r11
	ld	@rr2,r4
	ldctl	fcw,r10
	ld	r3,#%D000
	ldctl	fcw,r11
	ld	@rr2,r4
	ldctl	fcw,r10
	ld	r3,#%E000
	ldctl	fcw,r11
	ld	@rr2,r4
	ldctl	fcw,r10
! the registers of the contract (machine/bootcon.h) !
	ld	r2,r12
	inc	r2,#1
	ld	r3,r7
	ld	r4,r8
	ld	r5,r12
	ld	r6,r13
	jp	@r6

! pcopy(seg, off, from, words): words from segment 0 to physical seg:off !
_pcopy:
	ld	r4,%2(r15)
	sll	r4,#8
	ld	r5,%4(r15)
	ld	r3,%6(r15)
	ld	r1,%8(r15)
	ld	r2,#0
	ldctl	r0,fcw
	ldctl	r6,fcw
	set	r6,#15
	ldctl	fcw,r6
	ldir	@rr4,@rr2,r1
	ldctl	fcw,r0
	ret

! pulse(): INT-16 of the U880, "there is a message" !
_pulse:
	ld	r0,#BC_LATCH+16
	out	%0080,r0
	nop
	nop
	nop
	nop
	ld	r0,#BC_LATCH
	out	%0080,r0
	ret

_stop:
	halt
	jr	_stop

! write one mapper entry: segment r1, offset r3, value r4; through the table window !
entry_:
	ld	r0,r1
	add	r0,#64
	sll	r0,#8
	push	@r15,r2
	ld	r2,r0
	ldctl	fcw,r11
	ld	@rr2,r4
	ldctl	fcw,r10
	pop	r2,@r15
	ret

! stop with a message: r2 the text, r3 its length.  The message for the U880 is polled, its      !
! address goes to the word 0006 of physical memory (the reset vector is no longer needed).       !
fail:
	ld	r4,#msg
	add	r4,#BC_HOME
	ld	%6(r4),r2
	ld	%8(r4),r3
	ld	%0006,r4
	ld	r2,#_pulse
	call	@r2
stop:
	halt
	jr	stop
! the data of the boot program stand in the text: ldar takes their addresses !
msg:
WV %0400;WV %8100;WV %0000;WV %0000;WV %0000;WV %0000;WV %0000
scratch:
WV %0000
nomap:
WV %4253;WV %4420;WV %3830;WV %3030;WV %3A20;WV %6E6F;WV %206D;WV %6170;WV %7065;WV %722C;WV %2068;WV %616C;WV %7465;WV %640A;WV %0D00
nomapend:
nokern:
WV %4253;WV %4420;WV %3830;WV %3030;WV %3A20;WV %6E6F;WV %206B;WV %6572;WV %6E65;WV %6C2C;WV %2068;WV %616C;WV %7465;WV %640A;WV %0D00
nokernend:
end start
end boot
