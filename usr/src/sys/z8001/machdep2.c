/*
 * BSD 8000: of sys/pdp/machdep2.c startup() and boot().  Reading disk labels is work package M3.5.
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
#include "map.h"
#include "clist.h"
#include "namei.h"
#include "mount.h"
#include "callout.h"
#include "text.h"
#include "file.h"

#define	MAXCLICKS	65472		/* a click count is an int: 4 MB less one page */

u_int	bootfree, bootpages, bootupage;	/* registers of the boot program (mch_start.s) */
int	waittime = -1;
caddr_t	bootcsr;		/* no boot device register on this machine */
dev_t	bootdev;		/* register r4 of the boot program */
int	cputype = 8001;
bool_t	sep_id = 1;		/* separate I and D: always */
int	cpulvl = 7;		/* the interrupt level: that of the start code */
int	regsave[16];

size_t	physmem;		/* clicks of memory */
segm	seg5;			/* the normal SEG5: no access */
u_int	upclick;		/* the u page that is mapped: *ka6 */

extern	char version[];
extern	memaddr	bpaddr;		/* init_main.c */

/*
 * The pages of the boot program behind the data of the kernel: B000 to FFFF of physical memory
 * (machine/bootcon.h) are free once the kernel runs.
 */
#define	BOOTAREA	((memaddr)((MM_SEG5 / MM_PAGE) * 64))
#define	BOOTCLICKS	((u_int)((16 - MM_SEG5 / MM_PAGE) * 64))

startup()
{
	register memaddr i, freebase;
	u_long n;

	printf("\n%s\n", version);

	saveseg5(seg5);		/* must be done before clear() is called */
	/*
	 * What the boot program left in the windows goes: SEG5, SEG6 and the reserve below the
	 * u page are invalid.
	 */
	normalseg5();
	setwinu(0);
	tblput(MM_KSEG, (u_int)MM_RESERVE, 0);	/* the constant is a long */
	if (REMAP_AREA > SEG5)
		panic("remap > SEG5");
	upclick = bootupage * (MM_PAGE / 64);
	ka6 = &upclick;

	/*
	 * Zero and free all of core: behind the u page of process 0, and the pages of the boot
	 * program.
	 */
	n = (u_long)bootpages * (MM_PAGE / 64);
	physmem = n > MAXCLICKS ? MAXCLICKS : n;
	freebase = bootfree * (MM_PAGE / 64);
	maxmem = physmem - freebase;
	clear(BOOTAREA, BOOTCLICKS);
	clear(freebase, physmem - freebase);
	mfree(coremap, physmem - freebase, freebase);
	mfree(coremap, BOOTCLICKS, BOOTAREA);

	procNPROC = proc + nproc;
	textNTEXT = text + ntext;
	inodeNINODE = inode + ninode;
	fileNFILE = file + nfile;

#ifdef UCB_CLIST
#define C	(nclist * sizeof(struct cblock))
	if ((clststrt = malloc(coremap, btoc(C))) == 0)
		panic("clists");
#undef C
#endif

#ifdef EXTERNALITIMES
#define C (btoc(ninode * sizeof (struct icommon2)))
	if ((xitimes = malloc(coremap, C)) == 0)
		panic("xitimes");
	xitdesc = ((C - 1) << 8) | RW;
#undef C
#endif

	{
	register int B;

	nchsize = 8192 / sizeof(struct namecache);
	if (nchsize > (ninode * 11 / 10))
		nchsize = ninode * 11 / 10;
	B = (btoc(nchsize * sizeof(struct namecache)));
	if ((nmidesc.se_addr = malloc(coremap, B)) == 0)
		panic("nmidesc");
	nmidesc.se_desc = ((B - 1) << 8) | RW;
	namecache = (struct namecache *)SEG5;
	}

#define B	(size_t)(((long)nbuf * (MAXBSIZE)) / ctob(1))
	if ((bpaddr = malloc(coremap, B)) == 0)
		panic("buffers");
#undef B

	loginit();

	/*
	 * A struct xmount for each mount, several in a page (XMOUNT in mount.h).
	 */
#define	C	(btoc(sizeof (struct xmount)))
	for (i = 0; i < NMOUNT; i++) {
		if (i % (64 / C) == 0 && (freebase = malloc(coremap, 64)) == 0)
			panic("xmount");
		mount[i].m_extern = freebase + (i % (64 / C)) * C;
	}
#undef	C

	(void) initdisklabels();

	/*
	 * Initialize callouts
	 */
	callfree = callout;
	for (i = 1; i < ncallout; i++)
		callout[i-1].c_next = &callout[i];
}

/* reading of the labels of the disks: work package M3.5, there are none yet */
initdisklabels()
{
	return (0);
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
