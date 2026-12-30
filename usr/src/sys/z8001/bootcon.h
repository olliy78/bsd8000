/*
 * BSD 8000: the contract between the boot program (sys/z8001stand) and the start code of the kernel
 * (mch_start.s), and between the boot program and whoever puts the kernel into memory (M3.3: the
 * test; M3.5: the boot program itself from the disk).  Text: doc/kernel_build.md.  Read by the
 * assembler through cpp; the numbers are decimal or %hex as the assembler reads them.
 *
 * Input of the boot program, physical addresses:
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

#define	BC_HOME		%B000	/* the boot program moves itself here */
#define	BC_HEADER	%EC00	/* copy of the header of the kernel */
#define	BC_TEXTPAGE	16	/* page 0x10: physical 0x10000 */
#define	BC_DATAPAGES	11	/* data pages 0 to A: 0000 to AFFF */
#define	BC_BSSEND	%B000	/* BSS is cleared up to here */
#define	BC_LATCH	%00C7	/* latch: segment mode 2, level 7 */
#define	BC_MAPON	%0050	/* mapper register: MAPEN, PROTEN, context 0 */

/* protection bits of a mapper word */
#define	PT_V		1
#define	PT_W		2
#endif
