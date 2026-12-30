/* as for the Z8001 -- the keyword, condition and mnemonic tables, and data with initial values */
#include "as.h"

#include "as_tabd.h"

#define	NEL(a)	(sizeof(a) / sizeof(a[0]))
int	nkwtab = NEL(kwtab) - 1;	/* without the "" at the end */
int	nctab1 = NEL(ctab1) - 1;
int	nctab2 = NEL(ctab2) - 1;

int	pass = 0;
char	*yysptr = yysbuf;
FILE	*yyin = stdin;
int	d831e = 6;		/* kind of the next new symbol */
