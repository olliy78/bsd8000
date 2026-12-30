/*
 * as for the Z8001 -- the data of the parts (the MUTOS binary had one large
 * common block; here each thing has its own size and is checked).
 */
#include "as.h"

int	g8d06, g8d08, g8d0a, g8d0c, g8d0e, g8d10, g8d12, g8d22;
char	yysbuf[600];		/* holds the text of a whole constant */
int	yytchar, yylineno;
char	yytext[TOKLEN + 3];
int	yyleng;
int	cls[128];
int	g9042, g9044;
unsigned g9046;
int	g9048, g904a;
struct obj objtab[10];
int	*g90b0[10];		/* operands of the current instruction */
int	g90c4, g90c6;
char	*bufp2;
int	g90ca, g90cc, g90ce, g90d0;
int	g90d2[5];
int	g90dc, g90de, g90e0;
int	*g90e2;
int	uflag;
char	g90e6[200];
char	g91ae[200];
int	g9276, g9278;
char	numcls[10];		/* 8 digits, a counter byte and the end */
int	errcount, g9288;
int	outmod;			/* mode of the output */
char	*oname;
char	*curfile;
int	symarea[SYMWORDS];
char	*symcur, *symend, *symlim;
struct sym *outhead, *outtail;
long	strxlen;
char	cpool0[CPSIZE];
char	*gca06;
char	*curname;
struct sect sectab[8];
int	fd_out = -1;
int	objhdr[8];
int	gca80;
char	area3[100];
char	*bufp3;
char	area4[150];
char	*bufp4;
int	areas[NAREA];
int	gcc36;
char	ucbuf[TOKLEN + 1];
int	*gccb8;
int	gccba;
