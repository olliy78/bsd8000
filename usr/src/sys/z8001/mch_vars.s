! BSD 8000: the absolute symbols of the kernel.  u is struct user at the start of the u page !
! (machine/memmap.h, MM_UAREA), where the PDP-11 has _u = 0140000.                             !
mch_vars module
$NONSEGMENTED
#include <machine/memmap.h>
constant
	X	:= external
	W	:= word
	G	:= global
	L	:= label
$ABS MM_UAREA
G
_u	L
_u:
end mch_vars
