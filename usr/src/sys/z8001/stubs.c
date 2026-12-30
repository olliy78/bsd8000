/*
 * BSD 8000: every function of the machine dependent part that later work packages write, so that the
 * kernel links.  Each one calls panic() with its name.  design/stubs.txt says which package replaces
 * which (tests/test_stubs.py keeps the two equal).  The data here are filled by the start code and by
 * startup() when they exist.
 */

#include "param.h"
#include "../machine/seg.h"


/* M3.3 */
clkstart() { panic("clkstart"); }
cnopen() { panic("cnopen"); }
cnclose() { panic("cnclose"); }
cnrint() { panic("cnrint"); }
cnxint() { panic("cnxint"); }
cnstart() { panic("cnstart"); }
cnputc() { panic("cnputc"); }
cpu_sysctl() { panic("cpu_sysctl"); }
boot() { panic("boot"); }
setregs() { panic("setregs"); }
sendsig() { panic("sendsig"); }
sigreturn() { panic("sigreturn"); }
trap() { panic("trap"); }
syscall() { panic("syscall"); }
saveregs() { panic("saveregs"); }
savestate() { panic("savestate"); }
fptrap() { panic("fptrap"); }
start() { panic("start"); }
call() { panic("call"); }
emt() { panic("emt"); }
halt() { panic("halt"); }
delay() { panic("delay"); }
noop() { panic("noop"); }
idle() { panic("idle"); }
addupc() { panic("addupc"); }
savfp() { panic("savfp"); }
restfp() { panic("restfp"); }
stst() { panic("stst"); }
toyclk() { panic("toyclk"); }
_spl0() { panic("_spl0"); }
_splnet() { panic("_splnet"); }
_splsoftclock() { panic("_splsoftclock"); }
_splhigh() { panic("_splhigh"); }
spl0() { panic("spl0"); }
splbio() { panic("splbio"); }
splclock() { panic("splclock"); }
splhigh() { panic("splhigh"); }
spltty() { panic("spltty"); }
splx() { panic("splx"); }

/* M3.4 */
startup() { panic("startup"); }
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
caddr_t	bootcsr;
dev_t	bootdev;
int	cputype = 8001;
size_t	physmem;
int	sep_id = 1;		/* separate I and D: always */
segm	seg5;
int	icode[1];		/* the program of process 1 */
int	szicode = sizeof(icode);
