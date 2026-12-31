/*
 * BSD 8000: mapping of the kernel data space (doc/design.md, section 4).  What the shared code of
 * 2.11BSD says to sys/pdp/seg.h it says here: the windows SEG5 and SEG6, the prototype of a mapping
 * (segm) and the macros around it.  The bodies are functions of the machine dependent code, which
 * are in z8001/mmu.c and write the mapper through mch_map.s.
 */
#ifndef _SEG_
#define	_SEG_

#include <machine/memmap.h>

/* access abilities of a descriptor of the prototypes, as in sys/pdp/seg.h */
#define	RO	02		/* Read only */
#define	RW	06		/* Read and write */
#define	NOACC	0		/* Abort all accesses */
#define	ACCESS	07		/* Mask for access field */
#define	ED	010		/* Extension direction */
#define	TX	020		/* Software: text segment */
#define	ABS	040		/* Software: absolute address */
#define	WZ	0100		/* Software: warning page, the lowest of the stack */

/* a mapper word: the page number (4 MB: 10 bits) and the protection */
#define	PT_V	1		/* valid */
#define	PT_W	2		/* writable */
#define	PT_X	4		/* warning page */
#define	PGWORD(page, prot)	((((page) & 0xff) << 8) | (((page) >> 5) & 0x18) | (prot))

u_short	*ka6;			/* address of the mapping of the u page */
u_int	kdsa6;			/* saved mapping, if any */

/* the prototypes of the user segments live in the u area */
#define	UISA	((u_short *) u.u_uisa)
#define	UISD	((u_short *) u.u_uisd)
#define	UDSA	((u_short *) &u.u_uisa[16])
#define	UDSD	((u_short *) &u.u_uisd[16])

#define	REMAP_AREA	((caddr_t)&proc[0])
#define	SEG5		((caddr_t) MM_SEG5)
#define	SEG6		((caddr_t) MM_UWINDOW)

/* a saved mapping of a window: descriptor and address in clicks */
struct segm_reg {
	u_int	se_desc;
	u_int	se_addr;
};
typedef struct segm_reg segm;
typedef struct segm_reg mapinfo[2];	/* the windows 5 and u */

extern segm	seg5;			/* prototype mapping of SEG5 */

#define	mapout(bp)		normalseg5()
#define	mapseg5(addr, desc)	mapseg5f((u_int)(addr), (u_int)(desc))
#define	saveseg5(save)		saveseg5f(&(save))
#define	restorseg5(save)	restorseg5f(&(save))
#define	normalseg5()		restorseg5(seg5)

caddr_t	mapin();
#endif
