/* TEST ONLY (tests/test_md_guest.py): startup() calls mdtry() in the place of the first function of M3.4.
 * The requests go through mdstrategy() with buffers of this file (physical = data space) or at fixed
 * physical addresses above the kernel; the disk interrupt ends them while idle() waits. */
static struct buf tb[4];
static int wbuf[1024], rbuf[1024];		/* 2 KB each */
extern struct dkdevice md_dk[];
daddr_t mdsize();

static
mdwait(bp)
	struct buf *bp;
{
	long n = 0;

	while ((((volatile struct buf *)bp)->b_flags & B_DONE) == 0) {
		if (++n > 1000L) {
			printf("no interrupt\n");
			for (;;)
				;
		}
		idle();
	}
}

static struct buf *
mdgo(i, minor, blkno, xmem, addr, count, rd)
	int i, minor, xmem, rd;
	long blkno;
	u_int addr, count;
{
	register struct buf *bp = &tb[i];

	bp->b_flags = B_BUSY | (rd ? B_READ : B_WRITE);
	bp->b_dev = makedev(5, minor);
	bp->b_blkno = blkno;
	bp->b_bcount = count;
	bp->b_xmem = xmem;
	bp->b_un.b_addr = (caddr_t)addr;
	bp->b_error = 0;
	bp->b_resid = 0;
	mdstrategy(bp);
	return (bp);
}

static int mdseq;			/* number of the line: the test reads two screens that overlap */

static
mdsay(name, bp)
	char *name;
	register struct buf *bp;
{
	mdwait(bp);
	printf("%d %s: err %d %d resid %u\n", ++mdseq, name, (bp->b_flags & B_ERROR) != 0, bp->b_error, bp->b_resid);
}

mdtry()
{
	register int i;
	int bad;

	mdroot();
	(void) _spl0();
	printf("sizes %D %D %D\n", mdsize(makedev(5, 32)), mdsize(makedev(5, 33)), mdsize(makedev(5, 48)));

	/* write to swap, read back into another buffer */
	for (i = 0; i < 1024; i++)
		wbuf[i] = i * 7 + 0x1234;
	mdsay("write", mdgo(0, 33, (long)10, 0, (u_int)wbuf, 2048, 0));
	mdsay("read", mdgo(1, 33, (long)10, 0, (u_int)rbuf, 2048, 1));
	bad = 0;
	for (i = 0; i < 1024; i++)
		if (rbuf[i] != wbuf[i])
			bad++;
	printf("readback %d wrong\n", bad);

	/* 8 KB from sector 2000 to 0BF400..0C13FF: the first message of 4 KB would cross a boundary of 64 KB; and back to sector 3000 */
	mdsay("cross in", mdgo(0, 34, (long)2000, 0x0B, 0xF400, 8192, 1));
	mdsay("cross out", mdgo(0, 34, (long)3000, 0x0B, 0xF400, 8192, 0));

	/* four requests at once */
	for (i = 0; i < 4; i++)
		(void) mdgo(i, 33, (long)(200 - 40 * i), 0, (u_int)wbuf, 512, 0);
	for (i = 0; i < 4; i++)
		mdsay("queued", &tb[i]);

	/* the ends of partition a, and sector 1 */
	mdsay("last", mdgo(0, 32, (long)(11904 - 1), 0x0C, 0x4000, 1024, 1));
	mdsay("end", mdgo(0, 32, (long)11904, 0x0C, 0x4000, 1024, 1));
	mdsay("behind", mdgo(0, 32, (long)11905, 0x0C, 0x4000, 512, 1));
	mdsay("sector1", mdgo(0, 32, (long)1, 0, (u_int)wbuf, 512, 0));

	/* errors of the U880: a sector behind the drive, and a unit without a drive */
	md_dk[4].dk_parts[2].p_size = 20000;
	mdsay("beyond", mdgo(0, 34, (long)16500, 0, (u_int)rbuf, 512, 1));
	md_dk[6] = md_dk[4];
	mdsay("nodrive", mdgo(0, 48, (long)0, 0, (u_int)rbuf, 512, 1));

	/* and the driver goes on */
	mdsay("after", mdgo(0, 33, (long)10, 0x0C, 0x8000, 2048, 1));
	printf("mdtry done\n");
	for (;;)
		idle();
}

