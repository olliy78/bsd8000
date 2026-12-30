/*
 * BSD 8000: the device tables, in the form of sys/pdp/conf.c.  The disk of the mailbox is the only
 * block device (major 5, "md"; minor = unit * 8 + partition); the character majors that exist keep
 * the numbers of 2.11BSD, so that the entries of MAKEDEV for them stay.  Every other line of the
 * table is a device that the machine does not have.
 */

#include "param.h"
#include "conf.h"
#include "buf.h"
#include "time.h"
#include "ioctl.h"
#include "resource.h"
#include "inode.h"
#include "proc.h"
#include "clist.h"
#include "tty.h"

int	nulldev();
int	nodev();
int	rawrw();

/* the disk (z8001/stubs.c until M3.5) */
int	mdopen(), mdclose(), mdstrategy(), mdroot(), mdioctl();
daddr_t	mdsize();

struct bdevsw	bdevsw[] = {
/* 0 to 4: none */
	nodev,		nodev,		nodev,		nulldev,	NULL,	0,
	nodev,		nodev,		nodev,		nulldev,	NULL,	0,
	nodev,		nodev,		nodev,		nulldev,	NULL,	0,
	nodev,		nodev,		nodev,		nulldev,	NULL,	0,
	nodev,		nodev,		nodev,		nulldev,	NULL,	0,
/* md = 5 */
	mdopen,		mdclose,	mdstrategy,	mdroot,		mdsize,	0,
};
int	nblkdev = sizeof(bdevsw) / sizeof(bdevsw[0]);

int	cnopen(), cnclose(), cnread(), cnwrite(), cnioctl();
extern struct tty cons[];

int	logopen(), logclose(), logread(), logioctl(), logselect();
int	syopen(), syread(), sywrite(), syioctl(), syselect();

int	mmrw();
#define	mmselect	seltrue

#include "pty.h"
#if NPTY > 0
int	ptsopen(), ptsclose(), ptsread(), ptswrite(), ptsstop();
int	ptcopen(), ptcclose(), ptcread(), ptcwrite(), ptyioctl();
int	ptcselect();
extern	struct tty pt_tty[];
#else
#define	ptsopen		nodev
#define	ptsclose	nodev
#define	ptsread		nodev
#define	ptswrite	nodev
#define	ptsstop		nodev
#define	ptcopen		nodev
#define	ptcclose	nodev
#define	ptcread		nodev
#define	ptcwrite	nodev
#define	ptyioctl	nodev
#define	ptcselect	nodev
#define	pt_tty		((struct tty *)NULL)
#endif

int	fdopen();
int	ttselect(), seltrue();

#define	NONE	nodev, nodev, nodev, nodev, nodev, nodev, 0, nodev, nulldev

struct cdevsw	cdevsw[] = {
/* cn = 0 */
	cnopen,		cnclose,	cnread,		cnwrite,
	cnioctl,	nulldev,	cons,		ttselect,
	nulldev,
/* mem = 1 */
	nulldev,	nulldev,	mmrw,		mmrw,
	nodev,		nulldev,	0,		mmselect,
	nulldev,
/* 2 to 8: none */
	NONE, NONE, NONE, NONE, NONE, NONE, NONE,
/* tty = 9 */
	syopen,		nulldev,	syread,		sywrite,
	syioctl,	nulldev,	0,		syselect,
	nulldev,
/* ptc = 10 */
	ptcopen,	ptcclose,	ptcread,	ptcwrite,
	ptyioctl,	nulldev,	pt_tty,		ptcselect,
	nulldev,
/* pts = 11 */
	ptsopen,	ptsclose,	ptsread,	ptswrite,
	ptyioctl,	ptsstop,	pt_tty,		ttselect,
	nulldev,
/* 12, 13: none */
	NONE, NONE,
/* md = 14, the raw disk */
	mdopen,		mdclose,	rawrw,		rawrw,
	mdioctl,	nulldev,	0,		seltrue,
	mdstrategy,
/* 15 to 21: none */
	NONE, NONE, NONE, NONE, NONE, NONE, NONE,
/* log = 22 */
	logopen,	logclose,	logread,	nodev,
	logioctl,	nulldev,	0,		logselect,
	nulldev,
/* 23 to 25: none */
	NONE, NONE, NONE,
/* fd = 26 */
	fdopen,		nodev,		nodev,		nodev,
	nodev,		nodev,		0,		nodev,
	nodev,
};

int	nchrdev = sizeof(cdevsw) / sizeof(cdevsw[0]);

#define	MDBLK	5		/* block major of the disk */
#define	MDCHR	14		/* and its raw character major */

/*
 * Routine that identifies /dev/mem and /dev/kmem.
 */
iskmemdev(dev)
	register dev_t dev;
{

	if (major(dev) == 1 && (minor(dev) == 0 || minor(dev) == 1))
		return (1);
	return (0);
}

/*
 * Routine to determine if a device is a disk.
 */
isdisk(dev, type)
	dev_t dev;
	register int type;
{

	if (type == IFBLK)
		return (major(dev) == MDBLK);
	return (major(dev) == MDCHR);
}

/*
 * Routine to convert from character to block device number.
 */
chrtoblk(dev)
	register dev_t dev;
{

	if (major(dev) != MDCHR)
		return (NODEV);
	return (makedev(MDBLK, minor(dev)));
}

/*
 * The cdevsw[] index of the block device given.
 */
blktochr(dev)
	register dev_t dev;
{

	if (major(dev) != MDBLK)
		return (NODEV);
	return (MDCHR);
}
