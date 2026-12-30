/*
 * BSD 8000: the messages for the program of the U880 (doc/mailbox.md).  The word at 0006 of the
 * data space is the address of a message; bit 4 of the latch at port 80 announces it.
 */
#ifndef _MBX_
#define	_MBX_

struct mbx {
	char	mb_cmd;		/* 0: class (0 disk, 2 printer, 4 console and tty) */
	char	mb_unit;	/* 1: unit in the class */
	char	mb_dir;		/* 2: MB_READ or MB_WRITE; with MB_POLL no vector */
	char	mb_stat;	/* 3: 0 until the U880 is done */
	int	mb_seg;		/* 4: segment of the data, 0 */
	caddr_t	mb_addr;	/* 6: address of the data, physical = data space */
	u_int	mb_cnt;		/* 8: bytes */
	u_int	mb_blkh;	/* 10: disks: the upper half of the block, ignored */
	u_int	mb_blk;		/* 12: disks: sector of 512 bytes; the U880 copies 14 bytes */
};

#define	MB_DISK		0	/* disks, floppies and GIDE */
#define	MB_TTY		4	/* console and serial lines */
#define	MB_READ		0
#define	MB_WRITE	1
#define	MB_POLL		0x80	/* no vector: the status is polled */
#define	MB_GOOD		1	/* status of a disk: done; anything else is an error */

/* the vectors (low byte of the identifier; the high byte is the status byte A36) */
#define	V_CLOCK		0x02	/* high byte: ticks since the last one */
#define	V_DISK		0x0A	/* a disk is done; the high byte means nothing */
#define	V_KEY		0x22	/* high byte: the character */
#define	V_CNOUT		0x24	/* console output with a vector: not used */

#define	CNBUFSZ		64	/* bytes of one message of console output */

/* places in the fixed area of the data space (scb.s reserves it): data address = physical */
#define	MB_PTR		6	/* address of the message announced to the U880 */
#define	MB_CNMSG	64	/* message of the tty */
#define	MB_PUTMSG	80	/* message of printf */
#define	MB_CNOBUF	96	/* CNBUFSZ bytes */
#define	MB_PUTBUF	160	/* 4 bytes */
#define	MB_M8KC		768	/* 40 bytes: the unit table of M8KBOOT (md.h) */

#define	cnmsg		(*(struct mbx *)MB_CNMSG)
#define	putmsg		(*(struct mbx *)MB_PUTMSG)
#define	cnobuf		((char *)MB_CNOBUF)
#define	putbuf		((char *)MB_PUTBUF)
#endif
