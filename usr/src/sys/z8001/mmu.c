/*
 * BSD 8000: the machine dependent code of memory (doc/memory.md): the windows SEG5 and SEG6, copying
 * between physical pages, between kernel and user, and /dev/mem.  In the place of the parts of
 * sys/pdp/mch_copy.s, mch_click.s, mch_xxx.s and mem.c that move the segmentation registers.
 * The mapper itself is written by mch_map.s; estabur() and sureg() are in sys/sys/kern_mman.c.
 *
 * A click has 64 bytes, a page of the mapper 4096 (64 clicks).  coremap gives whole pages
 * (sys/sys/subr_rmap.c), so every piece of memory that is mapped begins at a page.
 */

#include "param.h"
#include "../machine/seg.h"

#include "user.h"
#include "proc.h"
#include "buf.h"
#include "uio.h"
#include "systm.h"

#define	KSEG	0		/* segment words of umove() and ustr() */
#define	USEG	0x100
#define	CHUNK	512		/* bytes moved at once with the interrupts off */
#define	CCLICK	(CHUNK / 64)

extern	u_int	cur5[4];	/* what SEG5 shows: two mapper words, descriptor, click */
extern	u_int	curu;		/* what SEG6 shows: its mapper word */

/*
 * SEG5 shows the memory at click addr, desc as in sys/pdp/seg.h.  addr is at a page boundary, but
 * for mapin() and the pieces of a shared page, whose callers add the offset to SEG5.
 * A desc without access gives an invalid window: the normal state.
 */
mapseg5f(addr, desc)
	u_int addr, desc;
{
	u_int w0, w1, page, prot;

	w0 = w1 = 0;
	if (desc & ACCESS) {
		prot = (desc & ACCESS) == RW ? PT_V|PT_W : PT_V;
		page = addr >> 6;
		w0 = PGWORD(page, prot);
		if ((addr & 63) + (desc >> 8) + 1 > 64)
			w1 = PGWORD(page + 1, prot);
	}
	setwin5(w0, w1, desc, addr);
}

saveseg5f(sp)
	register segm *sp;
{
	sp->se_desc = cur5[2];
	sp->se_addr = cur5[3];
}

restorseg5f(sp)
	register segm *sp;
{
	mapseg5f(sp->se_addr, sp->se_desc);
}

caddr_t
mapin(bp)
	register struct buf *bp;
{
	register u_int addr;

	addr = bftopaddr(bp);
	mapseg5f(addr, (DEV_BSIZE << 2) | RW);
	return (SEG5 + ((addr & 63) << 6) + ((u_int)bp->b_un.b_addr & 077));
}

#undef	mapout			/* seg.h has a macro of this name, for C */
mapout(bp)
	struct buf *bp;
{
	restorseg5f(&seg5);
}

/* m[0]: SEG5, m[1].se_desc: SEG6; SEG5 is normal after it */
savemap(m)
	register segm *m;
{
	saveseg5f(&m[0]);
	m[1].se_desc = curu;
	restorseg5f(&seg5);
}

restormap(m)
	register segm *m;
{
	restorseg5f(&m[0]);
	setwinu(m[1].se_desc);
}

/* count the swap in the u area of another process, seen through SEG6 */
ucountsw(addr)
	u_int addr;
{
	u_int old;

	old = curu;
	setwinu(PGWORD(addr >> 6, PT_V|PT_W));
	((struct user *)SEG6)->u_ru.ru_nswap++;
	setwinu(old);
}

/* copy count clicks, lowest first: from and to do not overlap inside one piece of CCLICK */
copy(from, to, count)
	register u_int from, to, count;
{
	register u_int n;

	while (count) {
		n = MIN(count, CCLICK);
		n = MIN(n, 64 - (from & 63));
		n = MIN(n, 64 - (to & 63));
		pcopy(PGWORD(from >> 6, PT_V), (from & 63) << 6,
		    PGWORD(to >> 6, PT_V|PT_W), (to & 63) << 6, n << 6);
		from += n;
		to += n;
		count -= n;
	}
}

clear(to, count)
	register u_int to, count;
{
	register u_int n;

	while (count) {
		n = MIN(count, CCLICK);
		n = MIN(n, 64 - (to & 63));
		pclear(PGWORD(to >> 6, PT_V|PT_W), (to & 63) << 6, n << 6);
		to += n;
		count -= n;
	}
}

/*
 * copyv(fromaddr, toaddr, count) with the two virtual_addr {click, offset} of sys/pdp given as
 * four words: count bytes (0 and 8 KB or more: nothing), even.  Returns 0.
 */
copyv(fclick, foff, tclick, toff, count)
	u_int fclick, foff, tclick, toff, count;
{
	register u_int n, f, t;

	if (count >= 8192)
		return (0);
	while (count) {
		f = (((fclick & 63) << 6) + foff) & (MM_PAGE - 1);
		t = (((tclick & 63) << 6) + toff) & (MM_PAGE - 1);
		n = MIN(count, CHUNK);
		n = MIN(n, MM_PAGE - f);
		n = MIN(n, MM_PAGE - t);
		pcopy(PGWORD((fclick + (foff >> 6)) >> 6, PT_V), f,
		    PGWORD((tclick + (toff >> 6)) >> 6, PT_V|PT_W), t, n);
		foff += n;
		toff += n;
		count -= n;
	}
	return (0);
}

/* does a piece of n bytes go over the end of the 64 KB? */
#define	WRAPS(a, n)	((u_int)(a) + (n) - 1 < (u_int)(a))

/*
 * As on the PDP-11, copyin(), copyout() and the i variants take even addresses only; an odd one
 * is EFAULT.  vcopyin(), vcopyout() and fmove() take any.
 */
#define	ODD(a, b)	(((u_int)(a) | (u_int)(b)) & 1)

/* from user data to the kernel, any address and count; 0 or EFAULT */
vcopyin(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (n == 0)
		return (0);
	if (WRAPS(from, n))
		return (EFAULT);
	return (umove(KSEG, to, USEG, from, n));
}

vcopyout(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (n == 0)
		return (0);
	if (WRAPS(to, n))
		return (EFAULT);
	return (umove(USEG, to, KSEG, from, n));
}

copyin(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (ODD(from, to))
		return (EFAULT);
	return (vcopyin(from, to, n));
}

copyout(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (ODD(from, to))
		return (EFAULT);
	return (vcopyout(from, to, n));
}

fubyte(addr)
	caddr_t addr;
{
	u_char c;

	return (umove(KSEG, (caddr_t)&c, USEG, addr, 1) ? -1 : c);
}

subyte(addr, value)
	caddr_t addr;
	int value;
{
	char c;

	c = value;
	return (umove(USEG, addr, KSEG, &c, 1) ? -1 : 0);
}

/* an odd address is an error, as on the PDP-11 */
fuword(addr)
	caddr_t addr;
{
	int w;

	if ((u_int)addr & 1)
		return (-1);
	return (umove(KSEG, (caddr_t)&w, USEG, addr, 2) ? -1 : w);
}

suword(addr, value)
	caddr_t addr;
	int value;
{
	if ((u_int)addr & 1)
		return (-1);
	return (umove(USEG, addr, KSEG, (caddr_t)&value, 2) ? -1 : 0);
}

copyinstr(from, to, maxlen, lencopied)
	caddr_t from, to;
	u_int maxlen, *lencopied;
{
	return (ustr(KSEG, to, USEG, from, maxlen, lencopied));
}

copyoutstr(from, to, maxlen, lencopied)
	caddr_t from, to;
	u_int maxlen, *lencopied;
{
	return (ustr(USEG, to, KSEG, from, maxlen, lencopied));
}

/*
 * The instruction space of the user (separate I and D, the mapped overlay): the data side of
 * segment 1 does not show it, so the words that sureg() and choverlay() made for it take the pages
 * into a copy window.  A page that is not there, or not writable: EFAULT.
 */
static
imove(uaddr, kaddr, n, write)
	register u_int uaddr, n;
	caddr_t kaddr;
	int write;
{
	register u_int w, c;

	if (n && WRAPS(uaddr, n))
		return (EFAULT);
	while (n) {
		w = ((u_short *)MM_UMAPPER)[uaddr / MM_PAGE];
		if ((w & PT_V) == 0 || (write && (w & PT_W) == 0))
			return (EFAULT);
		c = MIN(n, CHUNK);
		c = MIN(c, MM_PAGE - (uaddr & (MM_PAGE - 1)));
		wcopy(w, uaddr & (MM_PAGE - 1), kaddr, c, write);
		uaddr += c;
		kaddr += c;
		n -= c;
	}
	return (0);
}

copyiin(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (ODD(from, to))
		return (EFAULT);
	return (imove((u_int)from, to, n, 0));
}

copyiout(from, to, n)
	caddr_t from, to;
	u_int n;
{
	if (ODD(from, to))
		return (EFAULT);
	return (imove((u_int)to, from, n, 1));
}

fuibyte(addr)
	caddr_t addr;
{
	u_char c;

	return (imove((u_int)addr, (caddr_t)&c, 1, 0) ? -1 : c);
}

suibyte(addr, value)
	caddr_t addr;
	int value;
{
	char c;

	c = value;
	return (imove((u_int)addr, &c, 1, 1) ? -1 : 0);
}

fuiword(addr)
	caddr_t addr;
{
	int w;

	if ((u_int)addr & 1)
		return (-1);
	return (imove((u_int)addr, (caddr_t)&w, 2, 0) ? -1 : w);
}

suiword(addr, value)
	caddr_t addr;
	int value;
{
	if ((u_int)addr & 1)
		return (-1);
	return (imove((u_int)addr, (caddr_t)&value, 2, 1) ? -1 : 0);
}

/*
 * For uiofmove(): the fmove() of PL500 maps pages of the user into the kernel; here they are in
 * reach all the time, so it becomes copyin() and copyout().  read: from the kernel to the user.
 */
fmove(uaddr, kaddr, n, read, ispace)
	caddr_t uaddr, kaddr;
	u_int n;
	int read, ispace;
{
	if (ispace)
		return (imove((u_int)uaddr, kaddr, n, read));
	return (read ? vcopyout(kaddr, uaddr, n) : vcopyin(uaddr, kaddr, n));
}

/* clear a buffer, which is outside the data space */
clrbuf(bp)
	register struct buf *bp;
{
	bzero(mapin(bp), MAXBSIZE);
	mapout(bp);
}

/* a byte of physical memory, for drivers (the ECC routines of PL500) */
getmemc(addr)
	long addr;
{
	u_char c;

	wcopy(PGWORD((u_int)(addr >> 12), PT_V), (u_int)addr & (MM_PAGE - 1), (caddr_t)&c, 1, 0);
	return (c);
}

putmemc(addr, contents)
	long addr;
	int contents;
{
	char c;

	c = contents;
	wcopy(PGWORD((u_int)(addr >> 12), PT_V|PT_W), (u_int)addr & (MM_PAGE - 1), &c, 1, 1);
}

/*
 * /dev/mem (0), /dev/kmem (1), /dev/null (2) and /dev/zero (3), as sys/pdp/mem.c; SEG5 begins at a
 * page here, and the zeros are fewer, for the stack is short.
 */
mmrw(dev, uio, flag)
	dev_t dev;
	register struct uio *uio;
	int flag;
{
	register struct iovec *iov;
	int error = 0;
	register u_int c;
	u_int on;
	char zero[256];

	if (minor(dev) == 3)
		bzero(zero, sizeof (zero));
	while (uio->uio_resid && error == 0) {
		iov = uio->uio_iov;
		if (iov->iov_len == 0) {
			uio->uio_iov++;
			uio->uio_iovcnt--;
			if (uio->uio_iovcnt < 0)
				panic("mmrw");
			continue;
		}
		switch (minor(dev)) {

		case 0:
			mapseg5((u_int)(uio->uio_offset >> 6) & ~63,
			    ((btoc(8192) - 1) << 8) | RW);
			on = uio->uio_offset & (MM_PAGE - 1);
			c = MIN(iov->iov_len, 8192 - on);
			error = uiomove(SEG5 + on, c, uio);
			normalseg5();
			break;

		case 1:
			error = uiomove((caddr_t)uio->uio_offset, iov->iov_len, uio);
			break;

		case 2:
			if (uio->uio_rw == UIO_READ)
				return (0);
			c = iov->iov_len;
			iov->iov_base += c;
			iov->iov_len -= c;
			uio->uio_offset += c;
			uio->uio_resid -= c;
			break;

		case 3:
			if (uio->uio_rw == UIO_WRITE)
				return (EIO);
			c = MIN(iov->iov_len, sizeof (zero));
			error = uiomove(zero, c, uio);
			break;

		default:
			return (EINVAL);
		}
	}
	return (error);
}
