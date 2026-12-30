/*
 * as for the Z8001 -- the hash tables and the symbol table.
 *
 * The keywords (mnemonics, directives, condition codes) and the symbols have
 * their own open-addressing tables, hashed over the whole name.
 *
 * The symbols live in one array (symarea): the global ones grow up from its
 * start, the local ones down from its end.  Each takes only what its name
 * needs.  A name is significant to NAMELEN characters.
 */
#include "as.h"

static char	*kwhash[NKWHASH];	/* entries whose first member is the name */
static struct sym *symhash[NHASH];
static int	nhashed;

static
hashval(s, size)
register char *s;
int size;
{
	register unsigned h;
	register int n, c;

	h = 0;
	for (n = NAMELEN; n > 0 && (c = *s++ & 0177); n--)
		h = (h << 5) - h + c;
	return (h % (unsigned)size);
}

/* two names, equal up to NAMELEN characters? */
cmpname(a, b)
register char *a, *b;
{
	register int n, c;

	for (n = NAMELEN; n > 0; n--) {
		c = *a++ & 0177;
		if (c != (*b++ & 0177))
			return (0);
		if (c == 0)
			break;
	}
	return (1);
}

/* the keyword table entry with the name S, or 0 */
char *
kwfind(s)
char *s;
{
	register int h;
	register char *e;

	for (h = hashval(s, NKWHASH); e = kwhash[h]; ) {
		if (cmpname(s, *(char **)e))
			return (e);
		if (++h >= NKWHASH)
			h = 0;
	}
	return (0);
}

static
kwins(e)
char *e;
{
	register int h;

	for (h = hashval(*(char **)e, NKWHASH); kwhash[h]; )
		if (++h >= NKWHASH)
			h = 0;
	kwhash[h] = e;
}

/* the global symbol with the name S, or 0 */
struct sym *
hashfind(s)
char *s;
{
	register int h;
	register struct sym *sp;

	for (h = hashval(s, NHASH); sp = symhash[h]; ) {
		if (cmpname(s, sp->s_name))
			return (sp);
		if (++h >= NHASH)
			h = 0;
	}
	return (0);
}

static
hashins(sp)
register struct sym *sp;
{
	register int h;

	/* one slot stays free, so that a search ends */
	if (++nhashed >= NHASH)
		die("symbol table overflow");
	for (h = hashval(sp->s_name, NHASH); symhash[h]; )
		if (++h >= NHASH)
			h = 0;
	symhash[h] = sp;
}

/* enters the mnemonics (not the names starting with '#'), the keywords and the condition codes */
hashini()
{
	register struct kwent *kp;
	register struct mnent *mp;
	register struct ctent *cp;

	for (mp = mnem; *mp->m_name; mp++)
		if (*mp->m_name != '#')
			kwins((char *)mp);
	for (kp = kwtab; *kp->k_name; kp++)
		kwins((char *)kp);
	for (cp = ctab1; *cp->c_name; cp++)
		kwins((char *)cp);
	for (cp = ctab2; *cp->c_name; cp++)
		kwins((char *)cp);
}

/*
 * kwlook: the token of the keyword, condition code or mnemonic S, or 0;
 * sets yylval and the state of the scanner.
 */
kwlook(s)
char *s;
{
	register char *p;
	register char *r;
	register struct mnent *mp;
	register struct ctent *cp;
	register int *q;

	if ((p = kwfind(s)) == 0)
		return (0);
	if (g9044)
		goto dollar;
	if (p >= (char *)kwtab && p < (char *)(kwtab + nkwtab)) {
		yylval = (int)p;
		if (((struct kwent *)p)->k_tok == 15) {
			stpush();
			g8d0e = 0;
			g9042 = 0;
			g8d22 = 0;
		}
		return (((struct kwent *)p)->k_tok);
	}
	if (p >= (char *)ctab1 && p < (char *)(ctab1 + nctab1)) {
		cp = (struct ctent *)p;
		yylval = cp->c_val;
		if (cp->c_tok == 0x130) {
			g8d22 = 1;
			gccba = -1;
			g9048 = cp->c_val;
		}
		return (cp->c_tok);
	}
	if (p >= (char *)ctab2 && p < (char *)(ctab2 + nctab2))
		goto dollar;
	mp = (struct mnent *)p;
	q = &mp->m_w[1];
	g90dc = 0;
	goto m1;
m0:
	q++;
m1:
	g90dc |= *q;
	if (*q)
		goto m0;
	g9042 = 1;
	g9278 = 0;
	g9276 = 0;
	if (mp - mnem > 16) {
		r = s;
		while (*r++)
			;
		r -= 2;
		if (*r == 'L')
			g9278++;
		if (*r == 'B')
			g9276++;
	}
	yylval = (int)mp;
	g90e0 = (int)mp;
	return (0x131);
dollar:
	if (yytext[0] != '$')
		return (0);
	cp = (struct ctent *)p;
	yylval = cp->c_val;
	return (cp->c_tok);
}

/* the symbol behind SP */
struct sym *
symnext(sp)
register struct sym *sp;
{
	return ((struct sym *)((char *)sp + symsize(strlen(sp->s_name))));
}

/*
 * symadd: a new symbol with the name yytext.  N = 6: a global one, else a
 * local one.  Its type and value are 0, its number -1.
 */
struct sym *
symadd(n)
register int n;
{
	register char *p;
	register char *q;
	register struct sym *sp;
	int len, size;

	if (pass == 1)
		die("symbol not found in pass 1");
	for (len = 0; len < NAMELEN && yytext[len]; len++)
		;
	size = symsize(len);
	if (symend - symcur < size)
		die("symbol table overflow");
	if (n == 6) {
		sp = (struct sym *)symcur;
		symcur += size;
	} else {
		symend -= size;
		sp = (struct sym *)symend;
		d831e = 0;
	}
	p = sp->s_name;
	for (q = yytext; len > 0; len--)
		*p++ = *q++;
	*p = 0;
	sp->s_w = -1;
	if (n == 6)
		hashins(sp);
	return (sp);
}

static
undefined(name)
char *name;
{
	char buf[NAMELEN + 20];

	sprintf(buf, "undefined symbol %s", name);
	error('u', buf);
}

/*
 * symget: the symbol named yytext.  N = 6: a global one, else a local one of
 * the current procedure.  In pass 2 a symbol gets the next number of the
 * output table at its first use and its value is relocated.
 */
struct sym *
symget(n)
register int n;
{
	register struct sym *sp;

	if (n == 6) {
		if (!(sp = hashfind(yytext)))
			return (0);
	} else {
		for (sp = (struct sym *)symend; (char *)sp < symlim; sp = symnext(sp))
			if (cmpname(yytext, sp->s_name))
				goto found;
		return (0);
	}
found:
	d831e = 0;
	if (pass == 1) {
		switch (sp->s_t) {
		case 0x102:
		case 0x128:
			break;
		default:
			if (sp->s_w == -1) {
				sp->s_w = gca78;
				gca78++;
				switch (sp->s_t & ~0x20) {
				case 0:
					if (uflag)
						sp->s_t = 0x20;
					else {
						undefined(sp->s_name);
					}
					break;
				case 3:
				case 4:
					if (g9288 == 0)
						sp->s_v += sectab[sp->s_t & 7].se_d;
					break;
				}
				symout(sp);
			}
		}
	}
	return (sp);
}
