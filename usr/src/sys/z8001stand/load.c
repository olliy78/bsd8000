/*
 * BSD 8000: the boot program reads the kernel /unix from the file system of partition a of the root
 * disk (doc/kernel_build.md), in the place of boot.c and sys.c of sys/pdpstand: openi(), dlook()
 * and sbmap() are modelled on those of sys.c.  Called by boot.s with no mapper use and interrupts off; the
 * messages for the U880 are polled.  The header of the file goes to BC_HEADER, everything behind
 * it to BC_TEXTPAGE on (base, overlays, data one behind the other, as the file has them).
 */

#include "../h/param.h"
#undef	EXTERNALITIMES
#include "../h/inode.h"
#include "../h/fs.h"
#include "../h/dir.h"
#include "../machine/mbx.h"
#include "../machine/md.h"
#include "../machine/memmap.h"
#include "../machine/bootcon.h"

#define	HEADSIZE	48		/* struct exec and struct ovlhdr */
#define	TEXTPHYS	((long)BC_TEXTPAGE * MM_PAGE)
#define	MDMAJOR		5
#define	A_MAGIC		0xE831

struct	mbx msg;
int	unit;				/* the root disk */
long	fsize;				/* blocks of its file system */
int	blk[DEV_BSIZE / 2];		/* a block of the file */
long	dirblk[DEV_BSIZE / 4];		/* a block of a directory or of the i-list */
long	ind[NINDIR];			/* the single indirect block */
long	indno;				/* and its number */
long	addr[7];			/* of the inode that is open */
u_short	mode;
long	size;

long	sbmap();

/* a message to the U880 and wait for its answer */
static
send()
{
	msg.mb_dir |= MB_POLL;
	msg.mb_stat = 0;
	msg.mb_seg = 0;
	*(struct mbx *volatile *)MB_PTR = &msg;
	pulse();
	while (((volatile struct mbx *)&msg)->mb_stat == 0)
		;
}

/* a message on the console, then stop */
static
fail(s)
	char *s;
{
	register int n;

	for (n = 0; s[n]; n++)
		;
	msg.mb_cmd = MB_TTY;
	msg.mb_unit = 0;
	msg.mb_dir = MB_WRITE;
	msg.mb_addr = s;
	msg.mb_cnt = n;
	send();
	stop();
}

/* read block n of the file system, three tries */
static
devread(n, buf)
	long n;
	caddr_t buf;
{
	register int i;

	if (n < 0 || n >= fsize)
		fail("BSD 8000: bad block number on the root disk, halted\r\n");
	for (i = 0; i < 3; i++) {
		msg.mb_cmd = MB_DISK;
		msg.mb_unit = unit;
		msg.mb_dir = MB_READ;
		msg.mb_addr = buf;
		msg.mb_cnt = DEV_BSIZE;
		msg.mb_blkh = 0;
		msg.mb_blk = (u_int)n * (DEV_BSIZE / MD_SECTOR);
		send();
		if (msg.mb_stat == MB_GOOD)
			return;
	}
	fail("BSD 8000: disk read error, halted\r\n");
}

static
openi(n)
	ino_t n;
{
	register struct dinode *dp;
	register int i;

	devread((long)itod(n), (caddr_t)dirblk);
	dp = (struct dinode *)dirblk;
	dp += itoo(n);
	mode = dp->di_icom1.ic_mode;
	size = dp->di_icom1.ic_size;
	for (i = 0; i < 7; i++)
		addr[i] = dp->di_addr[i];
	indno = 0;
}

/*
 * Block bn of the open inode, 0 for a hole.  A kernel has at most 156 KB (40 base, 3 x 24
 * overlays, 44 data), so the four direct blocks and the single indirect one (260 KB) are enough:
 * of sbmap() of sys.c the double and triple indirect blocks are left out.
 */
static long
sbmap(bn)
	long bn;
{
	if (bn < NDADDR)
		return (addr[(int)bn]);
	bn -= NDADDR;
	if (bn >= NINDIR || addr[NDADDR] == 0)
		return ((long)0);
	if (indno != addr[NDADDR]) {
		devread(addr[NDADDR], (caddr_t)ind);
		indno = addr[NDADDR];
	}
	return (ind[(int)bn]);
}

/* block bn of the open inode into buf */
static
fread(bn, buf)
	long bn;
	int *buf;
{
	long n;
	register int i;

	if (n = sbmap(bn))
		devread(n, (caddr_t)buf);
	else
		for (i = 0; i < DEV_BSIZE / 2; i++)
			buf[i] = 0;
}

/* -> the inode number of name in the open directory, 0 when it is not there */
static ino_t
dlook(name, namlen)
	char *name;
	int namlen;
{
	long off;
	register struct direct *dp;
	register int i, at;

	if ((mode & IFMT) != IFDIR)
		return (0);
	for (off = 0; off < size; off += DEV_BSIZE) {
		fread(off / DEV_BSIZE, (int *)dirblk);
		for (at = 0; at < DEV_BSIZE; at += dp->d_reclen) {
			dp = (struct direct *)((char *)dirblk + at);
			if (dp->d_reclen < 8 || (dp->d_reclen & 3) || dp->d_reclen > DEV_BSIZE - at)
				fail("BSD 8000: bad directory on the root disk, halted\r\n");
			if (dp->d_ino == 0 || dp->d_namlen != namlen)
				continue;
			for (i = 0; i < namlen && dp->d_name[i] == name[i]; i++)
				;
			if (i == namlen)
				return (dp->d_ino);
		}
	}
	return (0);
}

/* n bytes of the block to physical memory at `to`, which may go over a boundary of 64 KB */
static
store(from, to, n)
	char *from;
	long to;
	u_int n;
{
	register u_int m;

	while (n) {
		m = -(u_int)to;			/* 0: a whole 64 KB */
		if (m == 0 || m > n)
			m = n;
		pcopy((u_int)(to >> 16), (u_int)to, from, m >> 1);
		from += m;
		to += m;
		n -= m;
	}
}

/* -> the boot device */
load()
{
	register struct m8kc *mc = (struct m8kc *)BC_M8KC;
	register u_int *h = (u_int *)blk;
	long total, off;
	u_int text, data;
	ino_t ino;
	register int i;

	unit = 0;
	if (mc->mc_mag[0] == 'M' && mc->mc_mag[1] == '8' && mc->mc_mag[2] == 'K' && mc->mc_mag[3] == 'C')
		unit = (mc->mc_res >> 8) & 0377;
	if (unit == 0 || unit >= NMD)
		unit = 2;

	fsize = 2;			/* the super block */
	devread((long)SBLOCK, (caddr_t)blk);
	fsize = ((struct fs *)blk)->fs_fsize;
	if (((struct fs *)blk)->fs_isize < 3 || fsize <= ((struct fs *)blk)->fs_isize ||
	    fsize > 32767)
		fail("BSD 8000: no file system on the root disk, halted\r\n");
	openi((ino_t)ROOTINO);
	if ((ino = dlook("unix", 4)) == 0)
		fail("BSD 8000: no file /unix, halted\r\n");
	openi(ino);
	if ((mode & IFMT) != IFREG || size < HEADSIZE)
		fail("BSD 8000: /unix: wrong magic, halted\r\n");

	fread((long)0, blk);
	text = 0;
	data = h[2];
	/* a_text of the base and the sizes of the overlays: whole pages */
	total = 0;
	if (h[0] == A_MAGIC && h[1] <= MM_BASETEXT && h[1] != 0 && (h[1] & (MM_PAGE - 1)) == 0 &&
	    data <= MM_SEG5 && h[3] <= MM_SEG5 - data) {
		total = h[1];
		for (i = 0; i < 15; i++) {
			if (h[9 + i] & (MM_PAGE - 1) || h[9 + i] > MM_OVTEXT || (i >= MM_NOVL && h[9 + i]))
				break;
			total += h[9 + i];
		}
		total += data;
		text = i == 15;
	}
	if (!text || size < HEADSIZE + total)
		fail("BSD 8000: /unix: wrong magic, halted\r\n");

	total += HEADSIZE;
	for (off = 0; off < total; off += DEV_BSIZE) {
		register u_int n, skip;

		if (off)
			fread(off / DEV_BSIZE, blk);
		n = total - off < DEV_BSIZE ? (u_int)(total - off) : DEV_BSIZE;
		n = (n + 1) & ~1;
		skip = 0;
		if (off == 0) {
			store((char *)blk, (long)(u_int)BC_HEADER, HEADSIZE);
			skip = HEADSIZE;
		}
		if (n > skip)
			store((char *)blk + skip, TEXTPHYS + off + skip - HEADSIZE, n - skip);
	}
	return ((MDMAJOR << 8) | (unit << 3));
}
