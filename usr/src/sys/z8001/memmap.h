/*
 * BSD 8000: the fixed addresses of the kernel, for C and assembler (doc/design.md, sections 4 and 5).
 * The numbers are decimal because the assembler reads them; tests/test_kernel_constants.py compares
 * them with design/memory.json.
 */
#ifndef _MEMMAP_
#define	_MEMMAP_

/* data space of the kernel segments */
#define	MM_PAGE		4096		/* 0x1000, one page of the mapper */
#define	MM_MAILBOX	64		/* 0x0040, messages read by the U880 */
#define	MM_DATA		1024		/* 0x0400, data and bss begin */
#define	MM_SEG5		45056		/* 0xB000, window SEG5, 8 KB; data and bss end */
#define	MM_UWINDOW	53248		/* 0xD000, u page of another process */
#define	MM_RESERVE	57344		/* 0xE000, invalid */
#define	MM_UAREA	61440		/* 0xF000, the u page: struct user */

/* the u page */
#define	MM_UMAPPER	62464		/* 0xF400, mapper words of the process */
#define	MM_UOVTAB	62528		/* 0xF440, overlay table of the user */
#define	MM_KRETSTACK	62608		/* 0xF490, return stack of the kernel overlays */
#define	MM_KSTACK	62864		/* 0xF590, lowest address of the kernel stack */

#define	MM_KRETENTRY	4		/* bytes of one entry of the return stack */
#define	MM_KRETENTRIES	64		/* entries */

/* segments of the Z8001 */
#define	MM_KSEG		0		/* kernel, base */
#define	MM_USEG		1		/* the running process */
#define	MM_OVSEG1	5		/* kernel overlay 1; 6 and 7 are overlays 2 and 3 */
#define	MM_NOVL		3		/* kernel overlays */

/* sizes of the text */
#define	MM_BASETEXT	40960		/* largest base */
#define	MM_OVTEXT	24576		/* largest overlay */
#endif
