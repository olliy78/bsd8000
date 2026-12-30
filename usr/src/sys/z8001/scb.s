! BSD 8000: the fixed area of the data space, 0000 to 03FF, in the place of sys/pdp/scb.s.  scb.o is !
! linked first, so that the data of everything else begin at 0400.  The word at 0006 is the address   !
! of the message for the U880; the messages and buffers that the U880 reads with physical addresses   !
! live here too (the drivers of M3.3 and M3.5 give them names).                                       !
scb module
$NONSEGMENTED
#include <machine/memmap.h>
constant
	I	:= internal
	L	:= label
$SECTION scb_d
I
scbfix	L
scbfix:
$REL $+MM_DATA
$SDEFAULT
end scb
