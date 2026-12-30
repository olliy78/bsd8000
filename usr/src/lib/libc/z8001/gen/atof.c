/*
 * atof(s) for the IEEE doubles of the Z8001 (instead of pdp/gen/atof.c, which is written for the range and the
 * arithmetic of the PDP-11).  The number is converted exactly with integers of many words and rounded once (half to
 * even); no floating point operation is done, so nothing traps.  Above the largest number: +-HUGE and ERANGE; below the
 * smallest one: 0, the floating point system has no denormals.  More than 36 significant digits are taken as
 * "something follows".
 *
 * c1 is linked with this file too (tools/tc.py): it is compiled by the seed compiler, which has no unsigned long, so
 * the words have 14 bits and all products fit into a long.  No headers.
 */

extern int errno;

#define	LIMBS	100		/* 1400 bits */
#define	BASE	16384
#define	MASK	16383
#define	DIGITS	36

static int n[LIMBS];		/* least significant first */
static int top;			/* words in use */

static
muladd(m, a)
int m, a;
{
	long c;
	register int i;

	c = a;
	for (i = 0; i < top; i++) {
		c += (long)n[i] * (long)m;
		n[i] = (int)(c & MASK);
		c >>= 14;
	}
	while (c && top < LIMBS) {
		n[top++] = (int)(c & MASK);
		c >>= 14;
	}
}

/* divide by d <= 10000; the remainder */
static
divide(d)
int d;
{
	long r;
	register int i;

	r = 0;
	for (i = top - 1; i >= 0; i--) {
		r = (r << 14) + n[i];
		n[i] = (int)(r / d);
		r %= d;
	}
	while (top && n[top - 1] == 0)
		top--;
	return ((int)r);
}

/* number of bits of the integer */
static
length()
{
	register int b, w;

	if (top == 0)
		return (0);
	b = (top - 1) * 14;
	for (w = n[top - 1]; w; w >>= 1)
		b++;
	return (b);
}

/* shift right by one bit; the bit that falls out */
static
halve()
{
	register int i, out, next;

	out = 0;
	for (i = top - 1; i >= 0; i--) {
		next = n[i] & 1;
		n[i] = (n[i] >> 1) | (out << 13);
		out = next;
	}
	while (top && n[top - 1] == 0)
		top--;
	return (out);
}

/* the 16 bits from bit p on */
static
field(p)
int p;
{
	register int i, v;

	v = 0;
	for (i = 15; i >= 0; i--) {
		v <<= 1;
		if ((n[(p + i) / 14] >> ((p + i) % 14)) & 1)
			v |= 1;
	}
	return (v);
}

double
atof(p)
register char *p;
{
	static union {
		double d;
		int s[4];
	} u;
	register int c, i;
	int neg, sig, dexp, e, eneg, sticky, bexp, s, seen;

	while (*p == ' ' || *p == '\t')
		p++;
	neg = 0;
	if (*p == '-') {
		neg = 0100000;
		p++;
	} else if (*p == '+')
		p++;
	for (i = 0; i < LIMBS; i++)
		n[i] = 0;
	top = 0;
	sig = 0;
	dexp = 0;
	sticky = 0;
	seen = 0;
	for (;; p++) {
		c = *p;
		if (c == '.' && !seen) {
			seen = 1;
			continue;
		}
		if (c < '0' || c > '9')
			break;
		c -= '0';
		if (sig < DIGITS) {
			if (sig || c) {
				muladd(10, c);
				sig++;
			}
			if (seen && dexp > -20000)
				dexp--;
		} else {
			if (c)
				sticky = 1;
			if (!seen && dexp < 20000)
				dexp++;
		}
	}
	if (*p == 'e' || *p == 'E') {
		p++;
		eneg = 0;
		if (*p == '-') {
			eneg = 1;
			p++;
		} else if (*p == '+')
			p++;
		for (e = 0; *p >= '0' && *p <= '9'; p++)
			if (e < 2000)
				e = e * 10 + *p - '0';
		dexp += eneg ? -e : e;
	}
	u.s[0] = neg;
	u.s[1] = u.s[2] = u.s[3] = 0;
	if (top == 0 || dexp + sig < -330)
		return (u.d);
	if (dexp + sig > 310)
		goto huge;
	bexp = 0;
	if (dexp >= 0) {
		for (e = dexp; e >= 4; e -= 4)
			muladd(10000, 0);
		while (e-- > 0)
			muladd(10, 0);
	} else {
		/* shift so far that the quotient has more than 54 bits */
		s = 60 + (int)((long)(-dexp) * 333 / 100) - length();
		if (s < 0)
			s = 0;
		bexp = -s;
		while (s-- > 0)
			muladd(2, 0);
		for (e = -dexp; e >= 4; e -= 4)
			if (divide(10000))
				sticky = 1;
		while (e-- > 0)
			if (divide(10))
				sticky = 1;
	}
	/* 53 bits and one more for the rounding */
	while (length() > 54) {
		if (halve())
			sticky = 1;
		bexp++;
	}
	while (length() < 54) {
		muladd(2, 0);
		bexp--;
	}
	c = halve();
	bexp++;
	if (c && (sticky || (n[0] & 1))) {
		muladd(1, 1);
		if (length() > 53) {
			halve();
			bexp++;
		}
	}
	e = bexp + 52 + 1023;
	if (e >= 2047)
		goto huge;
	if (e <= 0)
		return (u.d);
	u.s[0] = neg | (e << 4) | (field(48) & 15);
	u.s[1] = field(32);
	u.s[2] = field(16);
	u.s[3] = field(0);
	return (u.d);
huge:
	errno = 34;		/* ERANGE */
	u.s[0] = neg | 077757;
	u.s[1] = u.s[2] = u.s[3] = -1;
	return (u.d);
}
