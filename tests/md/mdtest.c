/*
 * The disk driver md.c as a program (tests/test_md_driver.py): this file plays the U880 and the rest
 * of the kernel.  The arguments are operations, one letter and its numbers; every message that the
 * driver sends and every request that ends is printed.
 */
#include "param.h"
#include "buf.h"
#include "conf.h"
#include "uio.h"
#include "ioctl.h"
#include "stat.h"
#include "file.h"
#include "disklabel.h"
#include "disk.h"
#include "map.h"
#include "../machine/mbx.h"
#include "../machine/md.h"

extern	struct mbx mdmsg;
extern	struct m8kc *mdtable;
extern	struct buf mdtab;
extern	struct dkdevice md_dk[];
long	atol();
daddr_t	mdsize();

struct	m8kc table;
struct	buf bufs[8];
struct	map coremap[1];
int	level;				/* splbio() depth */

splbio() { register int s = level; level = 5; return (s); }
splx(s) int s; { level = s; return (0); }

mbsend(m)
	register struct mbx *m;
{
	printf("msg %d %d %d %u %u %u %u %u %d\n", m->mb_cmd, m->mb_unit, m->mb_dir & 0377,
	    m->mb_seg, (u_int)m->mb_addr, m->mb_cnt, m->mb_blkh, m->mb_blk, m->mb_stat);
}

biodone(bp)
	register struct buf *bp;
{
	printf("done %d %d %u %d\n", (int)(bp - bufs), (bp->b_flags & B_ERROR) != 0,
	    bp->b_resid, bp->b_error);
	bp->b_flags |= B_DONE;
}

harderr(bp, s) struct buf *bp; char *s; { printf("harderr %s %d\n", s, minor(bp->b_dev)); }
log(level, fmt, a, b) int level; char *fmt; { printf("log "); printf(fmt, a, b); }
/* coremap, under another name: the libc has a malloc() of its own */
memaddr kmalloc(mp, size) struct map *mp; size_t size; { printf("malloc %u\n", size); return (1); }

rawrw(dev, uio, flag)
	dev_t dev;
	struct uio *uio;
{
	printf("rawrw\n");
	return (0);
}

copyv(fclick, foff, tclick, toff, count)
	u_int fclick, foff, tclick, toff, count;
{
	long from, to;

	from = ((long)fclick << 6) + foff;
	to = ((long)tclick << 6) + toff;
	/* the bounce buffer is the only address of this program */
	printf("copyv %ld %ld %u\n", from, to, count);
	return (0);
}

extern	int mdbounce[];

main(argc, argv)
	int argc;
	char **argv;
{
	register char **a;
	register struct buf *bp;
	int i, n, st, unit, fmt;
	struct uio uio;
	struct iovec iov;
	struct partinfo pi;
	struct disklabel lb;

	mdtable = &table;
	strncpy(table.mc_mag, "M8KC", 4);
	table.mc_ver = 1;
	table.mc_n = 8;
	printf("bounce %u\n", (u_int)mdbounce);
	for (a = argv + 1; *a; ) {
		switch (*(*a++)) {
		case 'T':		/* unit fmt blocks */
			unit = atoi(*a++);
			table.mc_u[unit].mu_fmt = atoi(*a++);
			table.mc_u[unit].mu_blks = atoi(*a++);
			break;
		case 'Q':		/* buf minor blkno bytes xmem addr read */
			bp = &bufs[atoi(*a++)];
			bp->b_dev = makedev(5, atoi(*a++));
			bp->b_blkno = atol(*a++);
			bp->b_bcount = (u_int)atol(*a++);
			bp->b_xmem = atoi(*a++);
			bp->b_un.b_addr = (caddr_t)(u_int)atol(*a++);
			bp->b_flags = B_BUSY | (atoi(*a++) ? B_READ : B_WRITE);
			bp->b_error = 0;
			bp->b_resid = 0;
			mdstrategy(bp);
			break;
		case 'I':		/* status: the message is done, the vector comes */
			mdmsg.mb_stat = atoi(*a++);
			mdintr();
			break;
		case 'N':		/* a vector without a finished message */
			st = mdmsg.mb_stat;
			mdmsg.mb_stat = 0;
			mdintr();
			mdmsg.mb_stat = st;
			break;
		case 'O':		/* minor mode */
			i = atoi(*a++);
			n = atoi(*a++);
			printf("open %d\n", mdopen(makedev(5, i), 0, n ? S_IFCHR : S_IFBLK));
			break;
		case 'S':		/* minor */
			printf("size %ld\n", mdsize(makedev(5, atoi(*a++))));
			break;
		case 'G':		/* minor: DIOCGPART */
			i = atoi(*a++);
			n = mdioctl(makedev(5, i), DIOCGPART, (caddr_t)&pi, FREAD);
			printf("gpart %d", n);
			if (n == 0)
				printf(" %ld %ld %d", pi.part->p_size, pi.part->p_offset, pi.part->p_fstype);
			printf("\n");
			break;
		case 'L':		/* minor cmd: DIOCGDINFO (0) or another */
			i = atoi(*a++);
			n = atoi(*a++);
			n = mdioctl(makedev(5, i), n ? DIOCWDINFO : DIOCGDINFO, (caddr_t)&lb, FREAD | FWRITE);
			printf("label %d", n);
			if (n == 0)
				for (i = 0; i < lb.d_npartitions; i++)
					printf(" %ld+%ld", lb.d_partitions[i].p_offset, lb.d_partitions[i].p_size);
			printf("\n");
			break;
		case 'W':		/* offset base length: mdrw */
			uio.uio_offset = atol(*a++);
			iov.iov_base = (caddr_t)(u_int)atol(*a++);
			iov.iov_len = atoi(*a++);
			uio.uio_iov = &iov;
			uio.uio_iovcnt = 1;
			printf("mdrw %d\n", mdrw(makedev(14, 32), &uio, 0));
			break;
		}
	}
	printf("end active %d level %d\n", mdtab.b_active, level);
	return (0);
}
