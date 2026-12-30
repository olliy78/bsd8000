/* as for the Z8001 -- directives, sections, initialization and the symbols of the output */
#include "as.h"

/*
 * symout: write the 8-byte symbol of SP and put it on the list of the names
 * for the string table.  A common symbol has its size as value.
 */
struct orec { long or_x; char or_t; char or_o; int or_v; };

symout(sp)
register struct sym *sp;
{
	struct orec rec;
	register int len;

	len = strlen(sp->s_name);
	rec.or_x = 0;
	if (len) {
		rec.or_x = strxlen + 4;
		strxlen += len + 1;
	}
	rec.or_t = sp->s_t;
	rec.or_o = 0;
	rec.or_v = sp->s_v;
	if (sp->s_t == 32)
		rec.or_v = sp->s_x == -1? 0: sp->s_x;
	sp->s_next = 0;
	if (outtail)
		outtail->s_next = sp;
	else
		outhead = sp;
	outtail = sp;
	owrite(ST_SYM, &rec, sizeof rec);
}


/* upname: the token text yytext in upper case, in ucbuf; returns ucbuf */
char *upname()
{
	register char *d;
	register unsigned c;
	register char *sp;

	d = ucbuf;
	sp = yytext;
	while (c = *sp++)
		*d++ = (c <= 'z' && c >= 'a') ? c - 32 : c;
	*d = 0;
	return (ucbuf);
}

/* upstr: as upname, for the string S */
char *upstr(s)
register char *s;
{
	register char *d;
	register unsigned c;

	d = ucbuf;
	while (c = *s++)
		*d++ = (c <= 'z' && c >= 'a') ? c - 32 : c;
	*d = 0;
	return (ucbuf);
}

/* clsini: fills the character class table cls[] (class masks, see setcls) */
clsini()
{
	setcls("01234567", 15);
	setcls("89", 7);
	setcls("abcdefABCDEF", 3);
	setcls("abcdefghijklmnopqrstuvwxyz", 0x901);
	setcls("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 0x811);
	setcls("_", 1);
	setcls("#|.?@<>()[]+-*/:=%", 0x20);
	setcls("rRfFhHlLqQ0123456789", 0x40);
	setcls("\f;\n\r", 0x400);
	setcls(" ,\t", 0x200);
	setcls("$", 0x800);
	setcls("'!~", 0x80);
}


/*
 * secdir: section switch or directive.  With a cell A: K = 2 the section is named by the last letter of its name
 * (b bss, d data, p text), 4 a label-fixing directive (value from A+4), 5 fill up to A+4 with zero bytes.  Without:
 * K = 1 sets gca80, 3 and 6 data, 7 text, 4 and 5 set or clear the locality flag g90ce, 0x6F ("o") aligns.
 */
secdir(k, a)
int k;
register int *a;
{
	register char *p;
	register int i;
	register int *sp;

	sp = a;
	if (a) {
		secsave();
		switch (k) {
		case 4:
			secsave();
			g90ce = 1;
			g9046 = sp[2];
			*sp = -1;
			return;
		case 5:
			secsave();
			p = (char *)sp[2];
			*sp = -1;
			while ((char *)g9046 < p) {
				outbyte(0);
				g9046++;
			}
			g90ce = 0;
			return;
		case 2:
			for (p = ((struct sym *)a)->s_name; *p; p++)
				;
			switch (p[-1]) {
			case 'P':
			case 'p':
				secsel(2);
				break;
			case 'D':
			case 'd':
				secsel(3);
				break;
			case 'B':
			case 'b':
				secsel(4);
				break;
			default:
				error('x', "illegal section name");
			}
			if (*a == 0)
				*a = 30;
			return;
		default:
			goto bad;
		}
	}
	switch (k) {
	default:
bad:
		error('x', "unimplemented ASSDIR");
		break;
	case 1:
		gca80 = 1;
		return;
	case 0x6F:
		if (g9046 & 1) {
			g9046++;
			outbyte(0);
		}
		return;
	case 4:
		secsave();
		g90ce = 1;
		return;
	case 5:
		secsave();
		g90ce = 0;
		return;
	case 7:
		secsel(2);
		return;
	case 3:
	case 6:
		secsel(3);
		return;
	}
}

/* the zero word written as relocation of a byte */
int zl0 = 0;


/* outbyte: writes the byte C to the first file of the current section and a 0 byte to the second one
   (unless the section is 4 = bss) */
outbyte(c)
char c;
{
	if (g90d0 != 4) {
		owrite(sectab[g90d0].se_a, &c, 1);
		owrite(sectab[g90d0].se_b, &zl0, 1);
	}
}


/* dirset: section 3 selected through secdir(6, 0); counts gcc36 up */
dirset()
{
	secdir(6, 0);
	gcc36++;
}


/* dirclr: gcc36 = 0, section 2 through secdir(7, 0) */
dirclr()
{
	gcc36 = 0;
	secdir(7, 0);
}


/* stpush: saves the parser state words on the two small stacks bufp3 (limit area3 + 94) and bufp4 */
stpush()
{
	if (bufp3 > area3 + 94) {
		error('g', "nesting too deep");
		return;
	}

	*((int *)bufp3)++ = g90cc;
	*((int *)bufp3)++ = g8d12;
	*((int *)bufp4)++ = g8d22;
	*((int *)bufp4)++ = g9042;
	*((int *)bufp4)++ = g8d0e;
	return;
}


/* stpop: restores the state words saved by stpush (reverse order) */
stpop()
{
	bufp4 -= 2;
	g8d0e = *(int *)bufp4;
	bufp4 -= 2;
	g9042 = *(int *)bufp4;
	bufp4 -= 2;
	g8d22 = *(int *)bufp4;
	bufp3 -= 2;
	g8d12 = *(int *)bufp3;
	bufp3 -= 2;
	g90cc = *(int *)bufp3;
}


/* getlab: a new generic (numeric) label: yytext = the counter string numcls; then the counter byte behind the
   8 numerals (9286) is incremented with decimal carry through at most 8 places; the symbol is created (pass 1) or fetched (pass 2). */
getlab()
{
	register char *p;
	register char *q;
	register int i;
	register struct sym *sp;

	p = yytext;
	q = numcls;
	while (*p++ = *q++)
		;
	q = numcls + 8;
	(*q)++;
	for (i = 8; i; i--) {
		if (*q < '9')
			goto ok;
		*q-- = '0';
		(*q)++;
	}
	error('g', "too many generic labels");
ok:
	if (pass == 0)
		sp = (struct sym *)symadd(30);
	else {
		sp = (struct sym *)symget(30);
		if (sp == 0)
			error('g', "generic label not found");
	}
	return ((int)sp);
}


/* labset: pass 1: the cell A gets the location counter as value (+2) and the section in its type */
labset(a)
register int *a;
{
	if (pass == 0) {
		a[1] = g9046;
		*a |= g90d0;
	}
}


/* cpool: reads the constant text of a directive up to the end of the line into the pool at gca06 (pass 1
   only; "!" starts/ends a comment, trailing blanks are cut off); returns the address of its last character, -1 at the end of
   the file, 0 on overflow (message "overflow of __constk__") */
cpool()
{

	register int c;

	if (pass == 0) {
		if (gca06 >= cpool0 + CPSIZE)
			die("constant text overflow");
		*gca06++ = 0;
	}
	do
		c = input();
	while (c == ' ' || c == '\t');
	if (c == 0)
		return (-1);
	for (;;) {
		switch (c) {
		case '\n':
		case '\f':
		case '\r':
			do
				c = *--gca06;
			while (c == ' ' || c == '\t');
			gca06++;
			return ((int)(gca06 - 1));
		default:
			if (pass == 0) {
				if (gca06 >= cpool0 + CPSIZE)
					die("constant text overflow");
				*gca06++ = c;
			}
			break;
		case '!':
			do
				c = input();
			while (c != '!' && c != 0);
			break;
		}
		c = input();
		if (c == 0)
			return (-1);
	}
}


/* secsave: g90ce == 1: reloads the location counter g9046 from the current section and clears g90ce;
   otherwise stores g9046 into the current section g90d0 */
secsave()
{
	if (g90ce == 1) {
		g90ce = 0;
		g9046 = sectab[g90d0].se_pc;
	} else
		sectab[g90d0].se_pc = g9046;
}


/* secsel: switches to section N (saves the location counter of the old one) */
secsel(n)
register int n;
{
	register struct sect *p;

	secsave();

	p = &sectab[n];
	g90d0 = n;
	g9046 = p->se_pc;
}

/* inifin: end of an initialization list: the symbol cell gccb8 gets its size if it has none, the
   remaining items (gccba, counted in units of g9048 bytes) are filled with zero bytes; resets g8d0c/g8d0e */
inifin()
{
	if (gccb8) {
		if (gccb8[2] == 0)
			gccb8[2] = (gccba + 1) * g9048 * -1;
		if (gccba > 0) {
			gccba *= g9048;
			g9046 += gccba;
			while (gccba-- != 0)
				outbyte(0);
		}
		gccb8 = 0;
	}
	g8d0e = g8d0c = 0;
}

/* inibeg: start of an initialization: cell A, unit size B, item count C (-1 = unknown).  Pass 1:
   location counter, size (C * B) and section into the cell; bit 5 with g8d06 == 6 */
inibeg(a, b, c)
register int *a;
int b, c;
{
	gccb8 = a;
	gccba = c;
	g9048 = b;
	if (pass == 0 && a) {
		a[1] = g9046;
		if (c != -1)
			a[2] = c * b;
		*a |= g90d0;
		if (g8d06 == 6)
			*a |= 32;
	}
}
