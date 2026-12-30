/*
 * as for the Z8001 -- declarations shared by the parts of the assembler.
 *
 * Taken from mutos8k (doc/from_mutos8k.md), where it was recovered from the
 * MUTOS 8000 binary; names such as g9046 are the addresses of that binary.
 * The object format is that of 2.11BSD (doc/object_format.md).
 */
#include <stdio.h>

/* limits (doc/object_format.md); tests/test_as_limits.py reads these lines */
#define	NAMELEN		32		/* significant characters of a name */
#define	TOKLEN		127		/* characters of a token that are kept */
#define	SYMWORDS	15000		/* words (of 2 bytes) for the symbols, their names included */
#define	NHASH		2503		/* slots of the symbol hash table, a prime */
#define	NKWHASH		757		/* slots of the keyword hash table, a prime */
#define	NAREA		400		/* procedures of a module */
#define	CPSIZE		616		/* bytes of constant text (name := value) */
#define	MAXREL		4096		/* symbols a relocation word can name */
#define	NFILE		32		/* source files on the command line */

/* output streams: each part of the object file is written at its own place */
#define	ST_TEXT		0
#define	ST_DATA		1
#define	ST_TREL		2
#define	ST_DREL		3
#define	ST_SYM		4
#define	ST_STR		5
#define	NSTREAM		6

struct kwent { char *k_name; int k_tok; };		/* keyword table */
struct ctent { char *c_name; int c_tok; int c_val; };	/* condition/flag/control register table */
struct mnent { char *m_name; int m_w[6]; };		/* mnemonic table */

extern struct kwent kwtab[];
extern struct ctent ctab1[], ctab2[];
extern struct mnent mnem[];		/* the last one is "" */
extern int nkwtab, nctab1, nctab2;	/* entries of the three tables */

/* a symbol: the header and the name, ended by a zero byte, padded to an even length */
struct sym {
	int s_t;			/* type */
	unsigned s_v;			/* value */
	int s_x;			/* size; common: bytes */
	unsigned s_w;			/* number in the symbol table of the output, -1: not written */
	struct sym *s_next;		/* next symbol in the order of the output */
	char s_name[2];
};
#define	SYMHDR		(sizeof(struct sym) - 2)
#define	symsize(len)	((SYMHDR + (len) + 1 + 1) & ~1)

extern int pass;			/* 0 during pass 1, 1 during pass 2 */
extern int d831e;			/* kind of the next new symbol */
extern int yydebug;			/* of the parser, always 0 */
extern char *yysptr;			/* lex frame: unput stack pointer */
extern FILE *yyin;
extern char *symcur;			/* end of the global symbols (grow upwards) */
extern char *symend;			/* lowest local symbol (they grow downwards) */
extern char *symlim;			/* upper end of the local symbols to search */
extern int symarea[];
#define	symtop		((char *)(symarea + SYMWORDS))
extern struct sym *outhead, *outtail;	/* symbols written, in order */
extern long strxlen;			/* bytes of names in the string table */

extern char yysbuf[];			/* unput stack */
extern int yytchar, yylineno, uflag, errcount, outmod;
extern char *oname, *curfile;
extern char *curname;			/* name of the module */
extern char numcls[];			/* counter of the generic labels, as text */
extern int fd_out;

/* section record; se_a and se_b are the streams of the code and of its relocation */
struct sect { unsigned se_pc; int se_a; int se_b; int se_c; int se_d; int se_e; };
extern struct sect sectab[];
extern char *gca06;			/* fill pointer of the constant text */
extern char cpool0[];			/* constant text */
extern char ucbuf[];
extern char *bufp2, *bufp3, *bufp4;
extern int areas[];			/* lapush/lapop */
extern char area3[], area4[];

/* scanner data */
struct obj { int o_t; long o_val; int o_ref; int o_x; };	/* scanner value cell */
extern struct obj objtab[10];
extern struct obj *getobj();
extern char yytext[];
extern int yyleng;
extern int cls[];			/* character class table */
extern int g8d06, g8d08, g8d0a, g8d0c, g8d0e, g8d10, g8d22;	/* set by the parser actions */
extern unsigned g9046;			/* location counter */
extern int g9042, g9044, g9048, g904a, g90dc, g90e0, g90ce, g90d0, g9276, g9278, g9288, gccba;
#ifndef IN_AS_Y		/* as_y.c declares yylval itself (as the union YYSTYPE) */
extern int yylval;
#endif
/* push a character back into the input */
#define	UNPUT(c) { yytchar = (c); if (yytchar == '\n') yylineno--; *yysptr++ = yytchar; }
extern int g90cc, g8d12, gcc36, gca80;

extern int objhdr[];
#define	gca70 objhdr[0]
#define	gca72 objhdr[1]
#define	gca74 objhdr[2]
#define	gca76 objhdr[3]
#define	gca78 objhdr[4]		/* number of symbols written */
extern int g90c4, g90c6, g90de;
extern int *g90b0[];
extern int g90d2[];
extern int *g90e2;
extern int *gccb8;

/* the mnemonic entry as the encoder sees it: class byte, operand count, template word */
struct mncl { char *mc_name; char mc_cls; char mc_cnt; int mc_w[5]; };
extern char g90e6[], g91ae[];		/* code and relocation words of one instruction */
extern int *cwp, *rwp, *cws, *rws;
extern int g90ca;

extern struct sym *symadd(), *symget(), *hashfind(), *symnext();
extern char *upname(), *upstr(), *kwfind();
