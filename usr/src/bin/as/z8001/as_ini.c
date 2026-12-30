/* as for the Z8001 -- initial values of data */
#include "as.h"

/* the relocation words of an initial value */
long zl1 = 0;

/* iniput: one initializer item from the operand cell A (value +2..+5, word +4): pass 2 writes it (1 byte,
   2/3 bytes as the word of opreg(), 4 bytes) to the file pair of the section (TEXT or DATA) and prints the listing
   line; the location counter advances by g9048.  The cell becomes -1 */
iniput(a)
register int *a;
{
	register int *p;
	register int fa;
	register int fb;
	int w;
	char cb;


	if (a == 0)
		error('x', "'?' not supported");
	else
		goto tst;
	goto fin;
lng:
	error('e', "longer than long not supported");
	goto done;
rest:
	if (g9048 > 4)
		goto lng;
	else {
		if (pass == 1) {
			switch (g90d0) {
			case 2:
				fa = ST_TEXT;
				fb = ST_TREL;
				break;
			case 3:
				fa = ST_DATA;
				fb = ST_DREL;
				break;
			default:
				error('e', "initialization only in TEXT or DATA!");
			}
			p = a + 1;
			if (g9048 < 4) {
				if (g9048 == 1) {
					cb = ((char *)a)[5];
					owrite(fa, &cb, 1);
					owrite(fb, &zl1, 1);
				} else {
					p++;
					g90e2 = a;
					w = opreg();
					owrite(fa, p, g9048);
					owrite(fb, &w, g9048);
				}
			} else {
				owrite(fa, p, g9048);
				owrite(fb, &zl1, g9048);
			}
		}
		g9046 += g9048;
	}
done:
	*a = -1;
fin:
	return;
tst:
	if (gccba-- != 0)
		goto rest;
	gccba = 0;
	error('e', "more initiators than expected");
	goto done;
}

/* and of a byte */
long zl2 = 0;

/* inibyte: one initializer item with the value C (a byte, from a character constant) in the data file
   pair of section 3: pass 2 writes it as word (units 1 and 2) or long (unit 4) */
inibyte(c)
char c;
{
	int w;
	long l;

	if (gccba-- != 0) {
		if (g9048 > 4)
			error('e', "longer than 'long' not supported");
		else {
			w = c;
			l = c;
			switch (g9048) {
			case 1:
			case 2:
				owrite(ST_DATA, &w, g9048);
				break;
			case 4:
				owrite(ST_DATA, &l, g9048);
				break;
			default:
				error('e', "type longer than LVAL");
				return;
			}
			owrite(ST_DREL, &zl2, g9048);
			g9046 += g9048;
		}
	} else {
		gccba = 0;
		error('e', "more initiators than expected");

		return;
	}
}

/* textsec: selects section 2 (TEXT); the cell A is defined there in pass 1 (type 2, bit 5 with g8d06 == 6);
   returns A */
textsec(a)
register int *a;
{
	secsel(2);
	if (pass == 0) {
		a[1] = g9046;
		*a = 2;
		if (g8d06 == 6)
			*a |= 32;
	}
	g8d10 = 0;
	d831e = 0;
	return ((int)a);
}

/* labtyp: the symbol of the cell A with the token 0x1B (see labsym) */
labtyp(a)
register int a;
{
	labsym(a, 27);
}

/*
 * nodeset: fill the cell A by the kind K (pass 2 only iniobj()): 0 the location counter, 1 a copy of the first four
 * words of the symbol B, 2 a value from B, 3 the pointer B as value.
 */
nodeset(a, k, b)
struct sym *a;
int k;
struct sym *b;
{
	char *p;
	char *q;
	int n;

	if (pass == 1) {
		iniobj();
		return;
	}
	a->s_x = -1;
	switch (k) {
	case 0:
		secsave();
		a->s_t = 2;
		a->s_v = g9046;
		break;
	case 1:
		p = (char *)a;
		q = (char *)b;
		n = 8;
		while (n > 0) {
			*p++ = *q++;
			n--;
		}
		a->s_x = -1;
		break;
	case 2:
		a->s_t = 1;
		a->s_v = b->s_x;
		iniobj();
		break;
	case 3:
		a->s_t = 20;
		a->s_v = (int)b;
		break;
	}
}


