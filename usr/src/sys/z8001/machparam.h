/*
 * BSD 8000: machine dependent constants for the Z8001, in the place of sys/pdp/machparam.h.
 * The names and, where the hardware allows, the values are those of the PDP-11.
 */
#ifndef ENDIAN
/*
 * Definitions for byte order,
 * according to byte significance from low address to high.
 */
#define	LITTLE	1234		/* least-significant byte first (vax) */
#define	BIG	4321		/* most-significant byte first */
#define	PDP	3412		/* LSB first in word, MSW first in long (pdp) */
#define	ENDIAN	BIG		/* byte order on the Z8001 */

/*
 * Macros for network/external number representation conversion.
 */
#if ENDIAN == BIG && !defined(lint)
#define	ntohl(x)	(x)
#define	ntohs(x)	(x)
#define	htonl(x)	(x)
#define	htons(x)	(x)
#else
#include <sys/types.h>
u_short	ntohs(), htons();
u_long	ntohl(), htonl();
#endif

#include <machine/limits.h>
#include <machine/memmap.h>

#define	NBPG		512		/* bytes/page */
#define	PGOFSET		(NBPG-1)	/* byte offset into page */
#define	PGSHIFT		9		/* LOG2(NBPG) */

#define	DEV_BSIZE	1024
#define	DEV_BSHIFT	10		/* log2(DEV_BSIZE) */
#define	DEV_BMASK	0x3ffL		/* DEV_BSIZE - 1 */

#define	CLSIZE		2
#define	CLSIZELOG2	1

/* the stack ends at FFFF and is whole pages: exec and grow() round up */
#define	SSIZE	64			/* initial stack size (*64 bytes) */
#define	SINCR	64			/* increment of stack (*64 bytes) */

/* machine dependent stuff for core files */
#define	TXTRNDSIZ	4096L		/* a page: ld -n rounds the text so */
#define	stacktop(siz)	(0x10000L)
#define	stackbas(siz)	(0x10000L-(siz))

/*
 * The u area is one page of the mapper: struct user, the mapper words, the return stack of the
 * kernel overlays and the kernel stack (memmap.h).  There is no stack for the network code yet.
 */
#define	USIZE		(MM_PAGE / 64)	/* clicks */

/*
 * Some macros for units conversion
 */
/* Core clicks (64 bytes) to segments and vice versa: the unit of mapping is a page of 4 KB */
#define	ctos(x)	(((x)+63)/64)
#define	stoc(x)	((x)*64)

/* Core clicks (64 bytes) to disk blocks */
#define	ctod(x)	(((x)+7)>>3)

/* clicks to bytes */
#define	ctob(x)	((x)<<6)

/* bytes to clicks */
#define	btoc(x)	((((unsigned)(x)+63)>>6))

/* these should be fixed to use unsigned longs, if we ever get them. */
#define	btodb(bytes)		/* calculates (bytes / DEV_BSIZE) */ \
	((long)(bytes) >> DEV_BSHIFT)
#define	dbtob(db)		/* calculates (db * DEV_BSIZE) */ \
	((long)(db) << DEV_BSHIFT)

/* clicks to KB */
#define	ctok(x)	(((x)>>4)&07777)

/*
 * Macros to decode the program status word (machine/psl.h).  The kernel has no supervisor mode; the
 * level is in the latch of the U880, and at level 0 only the vectored interrupts are enabled
 * (doc/design.md, section 7).
 */
#define	SUPVMODE(ps)	0
#define	USERMODE(ps)	(((ps) & PSL_SYSTEM) == 0)
#define	BASEPRI(ps)	(((ps) & PSL_VIE) != 0)

#define	DELAY(n)	{ long N = ((long)(n))<<1; while (--N > 0); }

/*
 * spl0 to spl7, splx and the names of the levels are functions (mch_xxx.s).
 */

/*
 * high int of a long
 * low int of a long
 */
#define	hiint(long)	(((int *)&(long))[0])
#define	loint(long)	(((int *)&(long))[1])

/*
 * SUPERADD is used to distinguish a supervisor-mode address from a
 * kernel mode address to insure uniqueness over both address spaces.
 */
#define	SUPERADD(add)	((int)(add)|01)
#define	KERNELADD(add)	((int)(add)&~01)
#define	ISSUPERADD(add)	((int)(add)&01)

#endif ENDIAN
