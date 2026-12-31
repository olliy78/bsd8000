/*
 * BSD 8000: the disks of the mailbox (doc/mailbox.md, section "Disks"): the units of the U880 side,
 * the table that M8KBOOT leaves in memory, and the fixed partition table.  Shared by the driver
 * (md.c) and the boot program (z8001stand).
 */
#ifndef _MD_
#define	_MD_

#define	NMD		8		/* units of the U880 side: 0-3 floppy, 4-7 GIDE */

/* disk types of the table of M8KBOOT */
#define	MDT_NONE	0
#define	MDT_HARD	4		/* GIDE drive, MD_HDSIZE sectors; 1 to 3 are floppies */

/*
 * The table of M8KBOOT: physical EB80, copied by the boot program to MB_M8KC in the data of the
 * kernel.  mc_res is the root unit (high byte, 0 = unit 2) and flags.
 */
struct m8kc {
	char	mc_mag[4];		/* "M8KC" */
	char	mc_ver;			/* 1 */
	char	mc_n;			/* 8 */
	u_int	mc_res;
	struct {
		char	mu_fmt;		/* MDT_* */
		char	mu_drv;		/* CP/A drive */
		u_int	mu_blks;	/* sectors of 512 bytes */
	} mc_u[NMD];
};

/*
 * The fixed partitions of a GIDE drive (16000 sectors): a, the file system; b, swap; c, the whole
 * drive.  A floppy has a and c, both the whole disk.  There are no labels on the disks: sector 1,
 * where 2.11BSD has them, is read by the U880 and holds a mark (doc/mailbox.md, "The root drive").
 */
#define	MD_HDSIZE	16000
#define	MD_ASIZE	11904
#define	MD_BSIZE	(MD_HDSIZE - MD_ASIZE)	/* 4096 sectors = 2 MB */

#define	MD_SECTOR	512		/* bytes of a sector of the U880 */
#define	MD_MAXIO	4096		/* largest count of one message */
#define	MD_RETRY	10		/* retries of a failed message */
#endif
