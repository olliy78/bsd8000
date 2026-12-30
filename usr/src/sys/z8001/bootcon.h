/*
 * BSD 8000: the contract between the boot program (sys/z8001stand) and the start code of the kernel
 * (mch_start.s), and between the boot program and whoever puts the kernel into memory (M3.3: the
 * test; M3.5: the boot program itself from the disk).  Text: doc/kernel_build.md.  Read by the
 * assembler through cpp; the numbers are decimal or %hex as the assembler reads them.
 *
 * The boot program reads /unix of the root disk (z8001stand/load.c) and leaves it so, physical
 * addresses:
 *	BC_HEADER	the first 48 bytes of /unix (struct exec and struct ovlhdr)
 *	BC_TEXTPAGE	base text, then overlay 1, 2, 3, each at a page boundary
 *	behind them	the initialised data (a_data bytes), the staging place
 *
 * Registers at the entry of `start' (segment 0, system mode, non segmented, interrupts off, mapper
 * on with protection, latch in segment mode 2 at level 7; the entry is the reset PC in the program
 * status area of the kernel):
 *	r2	first free page of memory
 *	r3	pages of memory (256 or 1024)
 *	r4	boot device (dev_t)
 *	r5	page of the u page of process 0, mapped at F000
 * start relies on nothing else.
 */
#ifndef _BOOTCON_
#define	_BOOTCON_

#define	BC_HOME		45056	/* 0xB000: the boot program moves itself here */
#define	BC_HEADER	60416	/* 0xEC00: copy of the header of the kernel */
#define	BC_TEXTPAGE	16	/* page 0x10: physical 0x10000 */
#define	BC_DATAPAGES	11	/* data pages 0 to A: 0000 to AFFF */
#define	BC_BSSEND	45056	/* 0xB000: BSS is cleared up to here */
#define	BC_LATCH	199	/* 0xC7: latch: segment mode 2, level 7 */
#define	BC_MAPON	80	/* 0x50: mapper register: MAPEN, PROTEN, context 0 */

/*
 * A kernel that is in memory already (tests: the debugger puts it there) is marked by BC_MARKVAL at
 * BC_MARK; the boot program uses the mark once and then reads no disk.  BC_BOOTDEV holds the boot
 * device for `start', 0 for a kernel that was in memory.
 */
#define	BC_MARK		60464	/* 0xEC30 */
#define	BC_MARKVAL	23205	/* 0x5AA5 */
#define	BC_BOOTDEV	60466	/* 0xEC32 */
#define	BC_M8KC		60288	/* 0xEB80: the unit table of M8KBOOT */

/* protection bits of a mapper word */
#define	PT_V		1
#define	PT_W		2
#endif
