! BSD 8000: the program status area (text, at 0000 of segment 0) and the fixed area of the data    !
! space (0000 to 03FF), in the place of sys/pdp/scb.s.  scb.o is linked first, so that the text    !
! begins with the PSA and the data of everything else begin at 0400.                               !
!                                                                                                 !
! PSA (Z8001, offsets): 00 reset, 08 extended instruction, 10 privileged instruction, 18 system    !
! call, 20 segment trap, 28 NMI, 30 NVI, 38 vectored interrupt (3A FCW, from 3C one long address  !
! for each even vector).  Every handler starts in system mode, not segmented, with the vectored    !
! interrupt off (FCW 4000).  The boot program jumps to the reset PC (offset 6).                   !
scb module
$NONSEGMENTED
#include <machine/memmap.h>
constant
	X	:= external
	I	:= internal
	G	:= global
	L	:= label
	E	:= entry
	PR	:= procedure
	WV	:= wval
X	_start	PR
X	_tepu	PR
X	_tpriv	PR
X	_tsc	PR
X	_tsegt	PR
X	_tnmi	PR
X	_tnvi	PR
X	_tvi	PR
G	_psa	PR
E
_psa:
WV %0;WV %4000;WV %0;WV _start
WV %0;WV %4000;WV %0;WV _tepu
WV %0;WV %4000;WV %0;WV _tpriv
WV %0;WV %4000;WV %0;WV _tsc
WV %0;WV %4000;WV %0;WV _tsegt
WV %0;WV %4000;WV %0;WV _tnmi
WV %0;WV %4000;WV %0;WV _tnvi
WV %0;WV %4000
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
WV %0;WV _tvi
! 128 vectors of the U880: 0, 2, ... 254 !
end _psa
! the fixed area of the data space: machine/mbx.h names the places !
$SECTION scb_d
I
scbfix	L
scbfix:
! 0006: message address; 0040: messages and buffers of the console (machine/mbx.h) !
$REL $+1024
$SDEFAULT
end scb
