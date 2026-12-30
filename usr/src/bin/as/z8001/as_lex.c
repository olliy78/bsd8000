/* as for the Z8001 -- the scanner */
#include "as.h"

#define TOK_NUMBER 293
#define TOK_CTL 296
#define TOK_IDENT 298

/* the next character, 0 at the end of the files */
input()
{
	if (yysptr > yysbuf)
		yytchar = *--yysptr;
	else {
		yytchar = nextc();
		if (yytchar == '\n')
			yylineno++;
		return (yytchar == EOF? 0: yytchar);
	}
	if (yytchar == '\n')
		yylineno++;
	return (yytchar);
}

/* the scanner: a switch over the class mask that plzlook() returns */
yylex()
{
	char ch;
	int radix, e, flg, brk, c, ty, v, m;
	register struct sym *sp;
	register char *s;
	register char *t;
	register struct obj *p;

	brk = 0;
	for (;;) {
	lp:
		c = plzlook();
		if (c < 0)
			return (0);
		if (c & ~0x800)
			c &= ~0x800;
		if (yydebug)
			fprintf(stderr, " nstr =0%o yytext=%s  \n", c, yytext);
		flg = 0;
		s = yytext;
		if (brk)
			goto l0bb6;
		switch ((unsigned)c) {
		case 0:
			if (yywrap())
				return (0);
			break;
		case 512:
			break;
		l0b1e:
			if (yyleng < TOKLEN)
				yytext[yyleng++] = ch;
			flg = 1;
		l0b38:
			ch = input();
			if (cls[ch & 0177] & 4)
				goto l0b1e;
			UNPUT(ch);
			if (flg == 0)
				goto l0c0e;
			flg = 0;
			yytext[yyleng] = 0;
			d831e = 30;
		l0bb6:
			switch (g8d06) {
			case 258:
				goto l0e78;
			}
			if (brk == 0)
				goto l0eb0;
			ty = 30;
			if (brk <= 1)
				goto l0eaa;
			yyleng++;
			s = yytext + (m = yyleng);
			t = s - 1;
		l0bf0:
			if (m-- == 0)
				goto l0ea6;
			*s-- = *t--;
			goto l0bf0;
		l0c0e:
			if (g9042 || g9044) {
				p = getobj();
				p->o_val = g9046;
				p->o_t = 34;
				yylval = (int)p;
				return (314);
			}
			return (36);
		case 296:
			return (296);
		case 2048:
			if (yyleng == 1)
				goto l0b38;
			g9044 = 1;
		case 321:
		case 257:
		case 259:
			s = (char *)upname();
		case 81:
		case 17:
		case 19:
			if (brk)
				goto l0bb6;
			e = kwlook(s);
			if (e == 0)
				goto l0bb6;
			return (e);
		case 1024:
			if (g9044 == 0)
				goto l0c94;
			g9044 = 0;
			goto l0c8e;
		l0c8a:
			g9042 = 0;
		l0c8e:
			return (315);
		l0c94:
			if (g9042)
				goto l0c8a;
			if (g8d22 == 0)
				goto lp;
			g8d22 = 0;
			goto l0c8e;
		case 128:
			if (yytext[0] == '~') {
				brk += yyleng;
				goto lp;
			}
			if (yytext[0] == '!') {
			l0cd0:
				ch = input();
				if (ch == '!')
					goto lp;
				if (ch == 0) {
					error('<', "comment not closed");
					return (0);
				}
				goto l0cd0;
			}
			if (yytext[0] != '\'')
				goto lp;
			while (--yyleng)
				UNPUT(ch = yytext[yyleng]);
			if (g8d22 || g9042 || g8d0c) {
				p = getobj();
				v = 0;
				if (g9048 == 4) {
					s = (char *)p + 2;
					if ((e = escchar()) == 512)
						goto l0dd4;
					*s++ = e;
					if ((e = escchar()) == 512)
						goto l0dd4;
					*s++ = e;
				} else
					s = (char *)&v;
				if ((e = escchar()) == 512)
					goto l0dd4;
				*s++ = e;
				*s = escchar();
			l0dd4:
				yylval = (int)p;
				if (g9048 == 4)
					return (314);
				p->o_val = v;
				return (314);
			}
			while ((e = escchar()) != 512)
				inibyte(e);
			return (302);
		case 1:
		case 3:
		case 67:
			s = yytext;
			if (*s != 'f' && *s != 'F')
				goto l0bb6;
			s++;
			v = 0;
			ch = *s++;
			if (!(cls[ch & 0177] & 4))
				goto l0bb6;
			v = ch - '0';
			if (v > 7)
				error('a', "illegal floating register");
			yylval = v;
			return (311);
		l0e78:
			if (yylval = sp = (struct sym *)symget(6))
				goto l0f20;
			sp = (struct sym *)symadd(6);
			yylval = (int)sp;
		l0e9e:
			return (TOK_IDENT);
		l0ea6:
			*s = '~';
		l0eaa:
			if (pass == 0)
				goto l0f10;
		l0eb0:
			sp = (struct sym *)symget(30);
			yylval = (int)sp;
			/* a local name found again binds to the same symbol (forward `jr $1' and the later `$1:') */
			if (sp && brk == 0 && sp->s_x == -1)
				sp = 0;
			if (sp)
				goto l0f20;
			if (yylval = sp = (struct sym *)symget(6))
				goto l0f20;
			ty = 6;
			if (d831e)
				ty = d831e;
			if (g8d10)
				ty = 30;
		l0f10:
			sp = (struct sym *)symadd(ty);
			yylval = (int)sp;
		l0f20:
			if (sp->s_t != TOK_CTL)
				goto l0fa0;
			s = (char *)sp->s_v;
			while (ch = *s--)
				UNPUT(ch);
			goto lp;
		l0fa0:
			if (g8d22 || g9042 || g8d0e) {
				p = getobj();
				yylval = (int)p;
				p->o_val = sp->s_v;
				p->o_ref = (int)sp;
				return (314);
			}
			if (brk == 0)
				goto l0e9e;
			brk = 0;
			return (297);
		case 65:
			s = yytext;
			v = 0;
			m = 0;
			switch (ch = *s++) {
			case 'R':
			case 'r':
				break;
			default:
				goto l0bb6;
			}
			switch (ch = *s++) {
			case 0:
				goto l0bb6;
			case 'R':
			case 'r':
				g904a = 2;
				goto l10b8;
			l1056:
				if (!(cls[ch & 0177] & 4))
					goto l0bb6;
				v *= 10;
				v += ch - '0';
				goto l10b8;
			case 'L':
			case 'l':
				m = 8;
				goto l10b2;
			case 'Q':
			case 'q':
				g904a = 4;
				goto l10b8;
			default:
				if (ch < '0' || ch > '9')
					goto l0bb6;
				s--;
			case 'H':
			case 'h':
			l10b2:
				g904a = 1;
			}
		l10b8:
			if (ch = *s++)
				goto l1056;
			if (v % g904a)
				error('a', "register type");
			yylval = v + m;
			return (294);
		case 71:
		case 79:
			radix = 10;
			while (yyleng--)
				UNPUT(ch = yytext[yyleng]);
			goto l117a;
		case 32:
			if (yytext[0] != '%')
				goto l1276;
			radix = 16;
		l117a:
			p = getobj();
			if (yytchar == '(') {
				ch = input();
				input();
				t = input();
				if (t != ')')
					error('g', "expecting '%(n)'-construct");
				radix = ch - '0';
			}
			while (cls[(ch = input()) & 0177] & 2) {
				p->o_val *= radix;
				p->o_val += ch <= '9' ? ch - '0' : ch <= 'F' ? ch - 55 : ch - 87;
			}
			UNPUT(ch);
			yylval = (int)p;
			p->o_t = 16;
			return (TOK_NUMBER);
		l1276:
			return (yytext[0]);
		default:
			error('g', "unknown character");
		}
	}
}

/* a free scanner value cell */
struct obj *getobj()
{
	register int i;

	for (i = 0; i < 10; i++)
		if (objtab[i].o_t == -1) {
			objtab[i].o_t = 0;
			objtab[i].o_val = 0L;
			objtab[i].o_ref = 0;
			return (&objtab[i]);
		}
	die("too many operands");
}

/* free all scanner value cells */
iniobj()
{
	register int i;

	for (i = 0; i < 10; i++)
		objtab[i].o_t = -1;
}

/*
 * Read characters while they have a class bit in common; the last mask is the
 * result, the text is in yytext (at most TOKLEN characters are kept).
 */
plzlook()
{
	register int c;
	register char *p;
	register int mask, last;

	if (g8d08) {
		yylval = cpool();
		return (296);
	}
	p = yytext;
	last = 0;
	mask = -1;
	for (;;) {
		c = input() & 0x7f;
		if ((mask &= cls[c]) == 0) {
			UNPUT(c);
			break;
		}
		if (p < yytext + TOKLEN)
			*p++ = c;
		last = mask;
		if (mask == 0x20)
			break;
	}
	*p = 0;
	yyleng = p - yytext;
	return (last);
}

/* is v in the zero-terminated list p? */
inlist(p, v)
int *p;
int v;
{
	if (p == 0)
		return (0);
	while (*p)
		if (*p++ == v)
			return (1);
	return (0);
}

/* one input, no more */
yywrap()
{
	return (1);
}

/* OR the class mask m into cls[] for every character of s */
setcls(s, m)
register char *s;
int m;
{
	register int i;
	char c;

	while (c = *s++) {
		i = c & 0x7f;
		cls[i] |= m;
	}
}

/* one (possibly %-escaped) character of a character constant; 0x200: the closing quote */
escchar()
{
	char c;

	if ((c = input()) == '\'')
		return (0x200);
	if (c == 0) {
		error('<', "string not closed");
		return (0x200);
	}
	if (c == '%') {
		switch (c = input()) {
		case '%':
			c = '%';
			break;
		case 'R':
		case 'r':
			c = '\r';
			break;
		case 'T':
		case 't':
			c = '\t';
			break;
		case 'L':
		case 'l':
			c = '\n';
			break;
		case 'P':
		case 'p':
			c = '\f';
			break;
		case 'Q':
		case 'q':
			c = '\'';
			break;
		default:
			c = (hexdig(c) << 4) + hexdig(input());
			break;
		}
	}
	return (c);
}

/* value of one hex digit; class bits: 2 hex digit, 4 decimal, 16 upper case */
hexdig(c)
char c;
{
	register int t;

	t = cls[c & 0177];
	if (t & 2) {
		if (t & 4)
			return (c - '0');
		if (t & 16)
			return (c - 55);
		return (c - 87);
	}
	error('g', "hex digit expected");
	return (0);
}
