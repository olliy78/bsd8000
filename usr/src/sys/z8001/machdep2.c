/*
 * BSD 8000: of sys/pdp/machdep2.c the first part of startup() and boot().  The sizing of memory,
 * the core map and the windows of startup() are work package M3.4; initdisklabels() is M3.5.
 */

#include "param.h"
#include "../machine/seg.h"

#include "dir.h"
#include "inode.h"
#include "user.h"
#include "proc.h"
#include "fs.h"
#include "buf.h"
#include "reboot.h"
#include "systm.h"

#define	MAXCLICKS	65472		/* a click count is an int: 4 MB less one page */

u_int	bootfree, bootpages, bootupage;	/* registers of the boot program (mch_start.s) */
int	waittime = -1;
caddr_t	bootcsr;		/* no boot device register on this machine */
dev_t	bootdev;		/* register r4 of the boot program */
int	cputype = 8001;
bool_t	sep_id = 1;		/* separate I and D: always */
int	cpulvl = 7;		/* the interrupt level: that of the start code */
int	regsave[16];

extern	char version[];
extern	size_t	physmem;

startup()
{
	u_long n;

	n = (u_long)bootpages * (MM_PAGE / 64);
	physmem = n > MAXCLICKS ? MAXCLICKS : n;

	printf("\n%s\n", version);
	printf("phys mem  = %D\n", ctob((long)physmem));

	saveseg5(seg5);		/* must be done before clear() is called */
}

/*
 * The registers: of the caller of panic(), for the dump of boot().
 */
static
dumpregs()
{
	register int i;

	for (i = 0; i < 16; i++)
		printf("r%d %x%s", i, regsave[i], i % 8 == 7 ? "\n" : " ");
}

boot(dev, howto)
	register dev_t dev;
	register int howto;
{
	register struct fs *fp;

	saveregs();
	/*
	 * Force the root filesystem's superblock to be updated,
	 * so the date will be as current as possible after
	 * rebooting.
	 */
	if (fp = getfs(rootdev))
		fp->fs_fmod = 1;
	if ((howto&RB_NOSYNC)==0 && waittime < 0 && bfreelist[0].b_forw) {
		waittime = 0;
		printf("syncing disks... ");
		(void) _splnet();
		/*
		 * Release inodes held by texts before update.
		 */
		xumount(NODEV);
		fsclean();
		{ register struct buf *bp;
		  int iter, nbusy;

		  for (iter = 0; iter < 20; iter++) {
			nbusy = 0;
			for (bp = &buf[nbuf]; --bp >= buf; )
				if (bp->b_flags & B_BUSY)
					nbusy++;
			if (nbusy == 0)
				break;
			printf("%d ", nbusy);
			delay(40000L * iter);
		  }
		}
		printf("done\n");
	}
	(void) _splhigh();
	if (panicstr)
		dumpregs();
	if (!(howto & RB_HALT) && (howto & RB_DUMP) && dumpdev != NODEV)
		dumpsys();
	/*
	 * The U880 loaded the kernel: there is no way back to it, so a
	 * reboot halts too.
	 */
	printf("halting\n");
	halt();
	/*NOTREACHED*/
}

/* about usec microseconds: one turn of the loop is taken as 8 us at 4 MHz (assumed) */
delay(usec)
	long usec;
{
	register long n;

	for (n = usec >> 3; n > 0; n--)
		;
}

/* sit and wait for an interrupt */
idle()
{
	register int s;

	s = splhigh();
	noproc = 1;
	(void) _spl0();
	waitint();
	(void) splx(s);
}
