/*
 * BSD 8000: the driver of the disks of the mailbox, major "md" (doc/mailbox.md, section "Disks").
 * minor = unit * 8 + partition.  The U880 program transfers sectors of 512 bytes, at most MD_MAXIO
 * bytes by one message, and never across a boundary of 64 KB of memory; it knows one request at a
 * time (a second one stops it).  So there is one queue for all units, ordered by disksort(), and
 * one message under way.  Form and names are those of the disk drivers of sys/pdpuba (rl.c).
 *
 * A buffer lies at the physical address b_xmem:b_un.b_addr, which the U880 takes as it is.  Only
 * a sector that lies across a boundary of 64 KB (possible in raw transfers of a user only) goes
 * through mdbounce[] in the data of the kernel and copyv().
 */

#include "param.h"
#include "buf.h"
#include "conf.h"
#include "user.h"
#include "systm.h"
#include "dk.h"
#include "file.h"
#include "ioctl.h"
#include "stat.h"
#include "map.h"
#include "uio.h"
#include "disklabel.h"
#include "disk.h"
#include "syslog.h"
#include "errno.h"
#include "../machine/seg.h"
#include "../machine/mbx.h"
#include "../machine/md.h"

struct	buf	mdtab;			/* the queue of the controller */
struct	dkdevice md_dk[NMD];
struct	mbx	mdmsg;			/* the message: kernel data = physical */
struct	m8kc *mdtable = (struct m8kc *)MB_M8KC;	/* a pointer: tests/md sets it */
int	mdbounce[MD_SECTOR / 2];

static	int	mdinit;			/* md_dk[] is filled */
static	u_int	mdlen;			/* bytes of the request under way */
static	u_int	mddone;			/* bytes of it that are transferred */
static	u_int	mdchunk;		/* bytes of the message under way */
static	int	mdbounced;		/* it goes through mdbounce[] */

daddr_t	mdsize();

/*
 * Fill the table of units from the table of M8KBOOT, once.
 */
static
mdattach()
{
	register struct m8kc *mc = mdtable;
	register struct partition *pi;
	register int unit;
	u_int blks;

	if (mdinit)
		return;
	mdinit = 1;
	if (mc->mc_mag[0] != 'M' || mc->mc_mag[1] != '8' || mc->mc_mag[2] != 'K' ||
	    mc->mc_mag[3] != 'C' || mc->mc_ver != 1) {
		printf("md: no unit table\n");
		return;
	}
	for (unit = 0; unit < NMD && unit < mc->mc_n; unit++) {
		blks = mc->mc_u[unit].mu_blks;
		if (mc->mc_u[unit].mu_fmt == MDT_NONE || blks == 0)
			continue;
		pi = md_dk[unit].dk_parts;
		md_dk[unit].dk_flags |= DKF_ALIVE;
		if (mc->mc_u[unit].mu_fmt == MDT_HARD) {
			pi[0].p_size = MD_ASIZE;
			pi[1].p_offset = MD_ASIZE;
			pi[1].p_size = MD_BSIZE;
			pi[1].p_fstype = FS_SWAP;
			pi[2].p_size = MD_HDSIZE;
		} else {
			pi[0].p_size = blks;
			pi[2].p_size = blks;
		}
		pi[0].p_fstype = pi[2].p_fstype = FS_V71K;
	}
}

mdroot()
{
	mdattach();
}

/* -> the unit of dev when its partition exists, else 0 */
static struct dkdevice *
mddisk(dev)
	dev_t dev;
{
	register struct dkdevice *disk;

	mdattach();
	if (dkunit(dev) >= NMD)
		return ((struct dkdevice *)0);
	disk = &md_dk[dkunit(dev)];
	if ((disk->dk_flags & DKF_ALIVE) == 0 || disk->dk_parts[dkpart(dev)].p_size == 0)
		return ((struct dkdevice *)0);
	return (disk);
}

/*ARGSUSED*/
mdopen(dev, flag, mode)
	dev_t dev;
	int flag, mode;
{
	register struct dkdevice *disk;
	register int mask;

	if ((disk = mddisk(dev)) == 0)
		return (ENXIO);
	mask = 1 << dkpart(dev);
	if (mode == S_IFCHR)
		disk->dk_copenmask |= mask;
	else if (mode == S_IFBLK)
		disk->dk_bopenmask |= mask;
	else
		return (EINVAL);
	disk->dk_openmask |= mask;
	return (0);
}

/*ARGSUSED*/
mdclose(dev, flag, mode)
	dev_t dev;
	int flag, mode;
{
	register struct dkdevice *disk = &md_dk[dkunit(dev)];
	register int mask;

	mask = 1 << dkpart(dev);
	if (mode == S_IFCHR)
		disk->dk_copenmask &= ~mask;
	else if (mode == S_IFBLK)
		disk->dk_bopenmask &= ~mask;
	else
		return (EINVAL);
	disk->dk_openmask = disk->dk_bopenmask | disk->dk_copenmask;
	return (0);
}

daddr_t
mdsize(dev)
	dev_t dev;
{
	register struct dkdevice *disk;

	if ((disk = mddisk(dev)) == 0)
		return ((daddr_t)-1);
	return ((daddr_t)disk->dk_parts[dkpart(dev)].p_size);
}

/*
 * Bytes of the request that lie inside the partition (b_blkno is at most its size).
 */
static u_int
mdlength(bp)
	register struct buf *bp;
{
	daddr_t left;
	u_int sectors;

	left = md_dk[dkunit(bp->b_dev)].dk_parts[dkpart(bp->b_dev)].p_size - bp->b_blkno;
	sectors = bp->b_bcount / MD_SECTOR + ((bp->b_bcount % MD_SECTOR) != 0);
	if ((daddr_t)sectors <= left)
		return (bp->b_bcount);
	return ((u_int)left * MD_SECTOR);
}

/*
 * As partition_check() of ufs_disksubr.c: a request at the end of the partition is an end of file,
 * one behind it an error, one that reaches over the end is shortened, and sector 1 of a drive (the
 * mark that the U880 reads) is not written.  b_bcount stays, so that b_resid can say what was not
 * transferred (partition_check() shortens it with dbtob(), which counts in units of 1024 bytes).
 */
mdstrategy(bp)
	register struct buf *bp;
{
	register struct dkdevice *disk;
	register struct partition *pi;
	daddr_t sn;
	int s;

	if ((disk = mddisk(bp->b_dev)) == 0) {
		bp->b_error = ENXIO;
		goto bad;
	}
	pi = &disk->dk_parts[dkpart(bp->b_dev)];
	if (bp->b_blkno < 0 || bp->b_blkno > (daddr_t)pi->p_size) {
		bp->b_error = EINVAL;
		goto bad;
	}
	if (bp->b_blkno == (daddr_t)pi->p_size || bp->b_bcount == 0) {
		bp->b_resid = bp->b_bcount;
		iodone(bp);
		return;
	}
	sn = bp->b_blkno + pi->p_offset;
	if ((bp->b_flags & B_READ) == 0 && sn <= LABELSECTOR &&
	    sn + (mdlength(bp) - 1) / MD_SECTOR >= LABELSECTOR) {
		bp->b_error = EROFS;
		goto bad;
	}
	bp->b_cylin = (int)sn;
	s = splbio();
	disksort(&mdtab, bp);
	if (mdtab.b_active == 0)
		mdstart();
	splx(s);
	return;
bad:
	bp->b_flags |= B_ERROR;
	iodone(bp);
}

/* begin the request at the head of the queue */
mdstart()
{
	register struct buf *bp;

	if ((bp = mdtab.b_actf) == NULL)
		return;
	mdtab.b_active = 1;
	mdtab.b_errcnt = 0;
	mddone = 0;
	mdlen = mdlength(bp);
	mdio();
}

/* the physical address of byte mddone of the buffer */
static long
mdphys(bp)
	register struct buf *bp;
{
	return (((long)(bp->b_xmem & 077) << 16) + (u_int)bp->b_un.b_addr + mddone);
}

/*
 * Send the message for the next piece: at most MD_MAXIO bytes, not across a boundary of 64 KB.
 * The count of a message is a multiple of 128 (the record of the U880): the last piece of a swap
 * may have 64 bytes less, and the memory behind it belongs to the same page.
 */
mdio()
{
	register struct buf *bp = mdtab.b_actf;
	register u_int n, cnt;
	long phys;
	daddr_t sn;
	u_int room;

	phys = mdphys(bp);
	n = MIN(mdlen - mddone, MD_MAXIO);
	cnt = (n + 127) & ~127;
	mdbounced = 0;
	room = -(u_int)phys;			/* 0: a whole 64 KB */
	if (room != 0 && cnt > room) {
		if (room >= MD_SECTOR) {
			n = cnt = room & ~(MD_SECTOR - 1);
		} else {
			mdbounced = 1;
			n = MIN(mdlen - mddone, MD_SECTOR);
			cnt = (n + 127) & ~127;
		}
	}
	mdchunk = n;
	sn = bp->b_blkno + md_dk[dkunit(bp->b_dev)].dk_parts[dkpart(bp->b_dev)].p_offset +
	    mddone / MD_SECTOR;
	if (mdbounced) {
		if (bp->b_flags & B_READ)
			;
		else {
			bzero((caddr_t)mdbounce, MD_SECTOR);
			copyv((u_int)(phys >> 6), (u_int)phys & 077,
			    (u_int)mdbounce >> 6, (u_int)mdbounce & 077, n);
		}
		mdmsg.mb_seg = 0;
		mdmsg.mb_addr = (caddr_t)mdbounce;
	} else {
		mdmsg.mb_seg = (int)(phys >> 16);
		mdmsg.mb_addr = (caddr_t)(u_int)phys;
	}
	mdmsg.mb_cmd = MB_DISK;
	mdmsg.mb_unit = dkunit(bp->b_dev);
	mdmsg.mb_dir = (bp->b_flags & B_READ) ? MB_READ : MB_WRITE;
	mdmsg.mb_stat = 0;
	mdmsg.mb_cnt = cnt;
	mdmsg.mb_blkh = 0;
	mdmsg.mb_blk = (u_int)sn;
	mbsend(&mdmsg);
}

/* the message is done (vector V_DISK) */
mdintr()
{
	register struct buf *bp;
	long phys;

	if (mdtab.b_active == 0 || ((volatile struct mbx *)&mdmsg)->mb_stat == 0)
		return;
	bp = mdtab.b_actf;
	if (mdmsg.mb_stat != MB_GOOD) {
		if (++mdtab.b_errcnt <= MD_RETRY) {
			mdio();
			return;
		}
		harderr(bp, "md");
		log(LOG_ERR, "status %x\n", mdmsg.mb_stat & 0377);
		bp->b_flags |= B_ERROR;
		bp->b_error = EIO;
	} else {
		if (mdbounced && (bp->b_flags & B_READ)) {
			phys = mdphys(bp);
			copyv((u_int)mdbounce >> 6, (u_int)mdbounce & 077,
			    (u_int)(phys >> 6), (u_int)phys & 077, mdchunk);
		}
		mddone += mdchunk;
		mdtab.b_errcnt = 0;
		if (mddone < mdlen) {
			mdio();
			return;
		}
	}
	mdtab.b_active = 0;
	mdtab.b_errcnt = 0;
	mdtab.b_actf = bp->av_forw;
	bp->b_resid = bp->b_bcount - mddone;
	iodone(bp);
	mdstart();
}

/*
 * Raw transfers of a user: whole sectors, from an even address.  The U880 counts in records of 128
 * bytes, so a shorter count would change memory behind the buffer.
 */
mdrw(dev, uio, flag)
	dev_t dev;
	register struct uio *uio;
	int flag;
{
	register struct iovec *iov;
	register int i;

	if ((u_int)uio->uio_offset % MD_SECTOR)
		return (EINVAL);
	for (i = 0, iov = uio->uio_iov; i < uio->uio_iovcnt; i++, iov++)
		if (((u_int)iov->iov_base & 1) || iov->iov_len % MD_SECTOR)
			return (EINVAL);
	return (rawrw(dev, uio, flag));
}

/*
 * The partition and the label, made from the fixed table; nothing is written.
 */
/*ARGSUSED*/
mdioctl(dev, cmd, data, flag)
	dev_t dev;
	u_int cmd;
	caddr_t data;
	int flag;
{
	register struct dkdevice *disk;
	register struct disklabel *lp;

	if ((disk = mddisk(dev)) == 0)
		return (ENXIO);
	switch (cmd) {
	case DIOCGPART:
		((struct partinfo *)data)->disklab = (struct disklabel *)0;
		((struct partinfo *)data)->part = &disk->dk_parts[dkpart(dev)];
		return (0);
	case DIOCGDINFO:
		lp = (struct disklabel *)data;
		bzero((caddr_t)lp, sizeof (*lp));
		lp->d_magic = lp->d_magic2 = DISKMAGIC;
		lp->d_secsize = MD_SECTOR;
		lp->d_nsectors = 32;
		lp->d_ntracks = 1;
		lp->d_secpercyl = 32;
		lp->d_secperunit = disk->dk_parts[2].p_size;
		lp->d_ncylinders = disk->dk_parts[2].p_size / 32;
		lp->d_npartitions = 3;
		bcopy((caddr_t)disk->dk_parts, (caddr_t)lp->d_partitions,
		    3 * sizeof (struct partition));
		return (0);
	}
	return (EINVAL);
}

/* the fixed partitions need no memory for labels */
initdisklabels()
{
	return (0);
}

memaddr
disklabelalloc()
{
	return (malloc(coremap, btoc(sizeof (struct disklabel))));
}
