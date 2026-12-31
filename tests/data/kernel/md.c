/* TEST ONLY (tests/kmem.py): a disk in memory in the place of the md driver, as sys/pdp/ram.c.  The debugger
 * puts the root file system at physical 200000; the swap area is behind it.  Never linked into the kernel that
 * is delivered.  Unit 0: root, 1024 KB; unit 1: swap, NSWAP sectors of 512 bytes. */
#include "buf.h"
#include "uio.h"
#include "ioctl.h"
#include "errno.h"

#define	RCLICK	0x8000		/* 200000 / 64 */
#define	SCLICK	0xC000		/* 300000 / 64 */
#define	NROOT	2048		/* sectors */
#ifndef NSWAP
#define	NSWAP	1984
#endif

mdopen() { return (0); }
mdclose() { return (0); }
mdroot() {}
mdioctl() { return (EINVAL); }

daddr_t
mdsize(dev)
	dev_t dev;
{
	return ((daddr_t)(minor(dev) ? NSWAP : NROOT));
}

mdstrategy(bp)
	register struct buf *bp;
{
	register u_int mem, disk;
	daddr_t size;

	size = mdsize(bp->b_dev);
	if (bp->b_blkno < 0 || bp->b_blkno + ((bp->b_bcount + 511) >> 9) > size ||
	    ((u_int)bp->b_un.b_addr & 077) || (bp->b_bcount & 077)) {
		printf("md: bad transfer %D %u\n", bp->b_blkno, bp->b_bcount);
		bp->b_flags |= B_ERROR;
		bp->b_error = EINVAL;
		iodone(bp);
		return;
	}
	mem = bftopaddr(bp);
	disk = (minor(bp->b_dev) ? SCLICK : RCLICK) + (u_int)bp->b_blkno * 8;
	if (bp->b_flags & B_READ)
		copy(disk, mem, bp->b_bcount >> 6);
	else
		copy(mem, disk, bp->b_bcount >> 6);
	bp->b_resid = 0;
	iodone(bp);
}
