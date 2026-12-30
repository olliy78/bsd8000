/*
 * BSD 8000: every function of the machine dependent part that later work packages write, so that the
 * kernel links.  Each one calls panic() with its name.  design/stubs.txt says which package replaces
 * which (tests/test_stubs.py keeps the two equal).  The data here are filled by the start code and by
 * startup() when they exist.
 */

#include "param.h"
#include "../machine/seg.h"


/* M3.4 */
mmrw() { panic("mmrw"); }
getmemc() { panic("getmemc"); }
putmemc() { panic("putmemc"); }
copy() { panic("copy"); }
clear() { panic("clear"); }
copyv() { panic("copyv"); }
fmove() { panic("fmove"); }
fubyte() { panic("fubyte"); }
fuibyte() { panic("fuibyte"); }
subyte() { panic("subyte"); }
suibyte() { panic("suibyte"); }
fuword() { panic("fuword"); }
fuiword() { panic("fuiword"); }
suword() { panic("suword"); }
suiword() { panic("suiword"); }
copyin() { panic("copyin"); }
copyiin() { panic("copyiin"); }
copyout() { panic("copyout"); }
copyiout() { panic("copyiout"); }
copyinstr() { panic("copyinstr"); }
copyoutstr() { panic("copyoutstr"); }
vcopyin() { panic("vcopyin"); }
vcopyout() { panic("vcopyout"); }
resume() { panic("resume"); }
clrbuf() { panic("clrbuf"); }
caddr_t
mapin() { panic("mapin"); }
#undef mapout			/* seg.h has a macro of this name */
mapout() { panic("mapout"); }
savemap() { panic("savemap"); }
restormap() { panic("restormap"); }
mapseg5f() { panic("mapseg5f"); }
saveseg5f() { panic("saveseg5f"); }
restorseg5f() { panic("restorseg5f"); }
ucountsw() { panic("ucountsw"); }

/* M3.5 */
initdisklabels() { panic("initdisklabels"); }
disklabelalloc() { panic("disklabelalloc"); }
mdopen() { panic("mdopen"); }
mdclose() { panic("mdclose"); }
mdstrategy() { panic("mdstrategy"); }
mdroot() { panic("mdroot"); }
mdioctl() { panic("mdioctl"); }
mdsize() { panic("mdsize"); }

/* M5.3 */
dumpsys() { panic("dumpsys"); }
dumpcore() { panic("dump"); }

/* data */
size_t	physmem;
segm	seg5;
