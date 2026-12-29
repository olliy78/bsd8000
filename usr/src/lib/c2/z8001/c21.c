/*
 * C object code improver-- second part, for the Z8001
 *
 * Takes the place of ../c21.c (PDP-11).  Functions, names and method are
 * those of that file.  The differences come from the machine:
 *
 *  - the destination is the first operand, immediates are '#', registers
 *    are words (rN), pairs (rrN), quadruples (rqN) and bytes (rhN, rlN),
 *    which overlap;
 *  - ld does not set the condition codes;
 *  - every instruction that is not known here makes c2 forget all it knows.
 *
 * regs[] holds for each register name the operand that currently has the
 * same value.  An entry is removed when the register, a register used in
 * the operand or the memory it names may have changed.
 */

#include "c2.h"

#define	SPR	15		/* r15 = SP */
#define	FPR	14		/* r14 = FP */
#define	QUAD	40		/* first code of rq0, rq4, ... */

/* kinds of operands */
#define	MIMM	1		/* #constant */
#define	MREG	2		/* a register */
#define	MFRAME	3		/* offset(FP) */
#define	MSTAT	4		/* symbol+offset */
#define	MIND	5		/* through a register */
#define	MSTACK	6		/* relative to SP */
#define	MUNK	7		/* not understood */

struct mref {
	int	mcl;
	int	moff;
	char	mbas[MAXCPS + 1];
};

char	rt1[LSIZE];		/* operands of the instruction */
char	rt2[LSIZE];
int	ccsz;			/* size of the operand in ccloc */
int	mhi, mlo;		/* registers found by opmask() */
int	ccbudget;

char	*findcon();

/* size in bytes of the operands of an instruction */
opsize(p)
struct node *p;
{
	if (p->subop == BYTE)
		return(1);
	if (p->subop == LONG)
		return(4);
	return(2);
}

/* size of the register of slot i */
ssize(i)
{
	if (i < 16)
		return(2);
	if (i < 24)
		return(4);
	return(1);
}

/* the high and low bytes a register code stands for: one bit per r0..r15 */
mslot(i)
register i;
{
	register int m;

	if (i < 16)
		mhi = mlo = 1 << i;
	else if (i < 24)
		mhi = mlo = 3 << 2*(i-16);
	else if (i < 32) {
		mhi = 0;
		mlo = 1 << (i-24);
	} else if (i < QUAD) {
		mhi = 1 << (i-32);
		mlo = 0;
	} else {
		m = 017 << 4*(i-QUAD);
		mhi = mlo = m;
	}
}

isword(c)
{
	return(c>='a' && c<='z' || c>='A' && c<='Z' || c>='0' && c<='9'
	 || c=='_' || c=='.' || c=='$' || c=='~');
}

/*
 * Register name at s: -> its code, or -1.  *lenp gets the length.
 */
regtok(s, lenp)
register char *s;
int *lenp;
{
	register int n;
	int kind, len;

	if (s[0]=='F' && s[1]=='P' && !isword(s[2])) {
		*lenp = 2;
		return(FPR);
	}
	if (s[0]=='S' && s[1]=='P' && !isword(s[2])) {
		*lenp = 2;
		return(SPR);
	}
	if (s[0] != 'r')
		return(-1);
	len = 1;
	kind = s[1];
	if (kind=='r' || kind=='q' || kind=='l' || kind=='h')
		len = 2;
	else
		kind = 'w';
	if (s[len] < '0' || s[len] > '9')
		return(-1);
	n = s[len++] - '0';
	if (s[len] >= '0' && s[len] <= '9')
		n = n*10 + s[len++] - '0';
	if (isword(s[len]) || n > 15)
		return(-1);
	*lenp = len;
	switch (kind) {
	case 'w':
		return(n);
	case 'r':
		if (n&1)
			return(-1);
		return(16 + n/2);
	case 'q':
		if (n&3)
			return(-1);
		return(QUAD + n/4);
	case 'l':
		if (n > 7)
			return(-1);
		return(24 + n);
	}
	if (n > 7)
		return(-1);
	return(32 + n);
}

/* the registers named anywhere in an operand text, into mhi and mlo */
opmask(as)
char *as;
{
	register char *s;
	register int hi, lo;
	int i, len;

	hi = lo = 0;
	for (s = as; *s; s++) {
		if (s != as && (isword(s[-1]) || s[-1]=='%'))
			continue;
		if ((i = regtok(s, &len)) >= 0) {
			mslot(i);
			hi |= mhi;
			lo |= mlo;
		}
	}
	mhi = hi;
	mlo = lo;
}

/* the code of the register that the whole string names, or -1 */
isreg(as)
char *as;
{
	register int i;
	int len;

	i = regtok(as, &len);
	if (i >= 0 && as[len])
		return(-1);
	return(i);
}

/* [%]digits -> value; returns the end or 0 */
char *
numval(as, vp)
char *as;
int *vp;
{
	register char *s;
	register int n, c;
	int base, any;

	s = as;
	base = 10;
	if (*s=='%') {
		base = 16;
		s++;
	}
	n = 0;
	any = 0;
	for (;;) {
		c = *s;
		if (c>='0' && c<='9')
			c -= '0';
		else if (base==16 && c>='a' && c<='f')
			c -= 'a' - 10;
		else if (base==16 && c>='A' && c<='F')
			c -= 'A' - 10;
		else
			break;
		n = n*base + c;
		any++;
		s++;
	}
	if (any == 0)
		return(0);
	*vp = n;
	return(s);
}

/* "#[-][%]number" -> 1 and the value */
immval(as, vp)
char *as;
int *vp;
{
	register char *s;
	register int neg;

	s = as;
	if (*s++ != '#')
		return(0);
	neg = 0;
	if (*s=='-') {
		neg++;
		s++;
	}
	s = numval(s, vp);
	if (s==0 || *s)
		return(0);
	if (neg)
		*vp = -*vp;
	return(1);
}

/* [-]number at the start of as, or symbol and offsets: into m */
symoff(as, m)
char *as;
register struct mref *m;
{
	register char *s, *b;
	int v, neg, sum;

	s = as;
	sum = 0;
	/* "%A+__iob" */
	if (*s=='%' || *s>='0' && *s<='9') {
		s = numval(s, &v);
		if (s==0 || *s++ != '+')
			return(0);
		sum = v;
	}
	if (*s!='_' && !(*s=='L' && s[1]>='0' && s[1]<='9'))
		return(0);
	b = m->mbas;
	while (isword(*s)) {
		if (b >= &m->mbas[MAXCPS])
			return(0);
		*b++ = *s++;
	}
	*b = 0;
	while (*s=='+' || *s=='-') {
		neg = *s++ == '-';
		s = numval(s, &v);
		if (s==0)
			return(0);
		sum += neg? -v: v;
	}
	if (*s)
		return(0);
	m->moff = sum;
	return(1);
}

/* what kind of operand is as? */
mclass(as, m)
char *as;
register struct mref *m;
{
	register char *s;
	int i, v, neg;

	m->moff = 0;
	m->mbas[0] = 0;
	if (*as=='#')
		return(m->mcl = MIMM);
	if (isreg(as) >= 0)
		return(m->mcl = MREG);
	opmask(as);
	if (mhi & (1<<SPR))
		return(m->mcl = MSTACK);
	if (*as=='@') {
		i = isreg(as+1);
		return(m->mcl = i>=0 && i<16? MIND: MUNK);
	}
	for (s = as; *s; s++)
		if (*s=='(') {
			if (equstr(s, "(FP)") || equstr(s, "(r14)")) {
				s = as;
				neg = 0;
				if (*s=='-') {
					neg++;
					s++;
				}
				s = numval(s, &v);
				if (s==0 || *s!='(')
					return(m->mcl = MUNK);
				m->moff = neg? -v: v;
				return(m->mcl = MFRAME);
			}
			return(m->mcl = (mhi|mlo)? MIND: MUNK);
		}
	if ((mhi|mlo)==0 && symoff(as, m))
		return(m->mcl = MSTAT);
	return(m->mcl = MUNK);
}

/*
 * May a write of dsz bytes to d change the vsz bytes at v?  Different
 * symbols are different objects; a symbol is not in the stack frame;
 * a pointer may point anywhere.
 */
alias(d, dsz, v, vsz)
register struct mref *d, *v;
{
	if (d->mcl==MSTACK)
		return(v->mcl != MSTAT);
	if (d->mcl==MIND || d->mcl==MUNK || v->mcl==MIND || v->mcl==MUNK
	 || v->mcl==MSTACK)
		return(1);
	if (d->mcl != v->mcl)
		return(0);
	if (d->mcl==MSTAT && !equstr(d->mbas, v->mbas))
		return(0);
	return(d->moff < v->moff+vsz && v->moff < d->moff+dsz);
}

/* the registers in hi and lo have changed */
kill(hi, lo)
{
	register int i;

	for (i = 0; i < NSLOT; i++) {
		if (regs[i][0]==0)
			continue;
		mslot(i);
		if ((mhi&hi) || (mlo&lo)) {
			regs[i][0] = 0;
			continue;
		}
		opmask(regs[i]);
		if ((mhi&hi) || (mlo&lo))
			regs[i][0] = 0;
	}
	if (ccloc[0]) {
		opmask(ccloc);
		if ((mhi&hi) || (mlo&lo))
			ccloc[0] = 0;
	}
}

/* memory described by d, dsz bytes, has been written */
memkill(d, dsz)
struct mref *d;
{
	register int i;
	struct mref v;

	for (i = 0; i < NSLOT; i++) {
		if (regs[i][0]==0)
			continue;
		if (mclass(regs[i], &v)==MIMM || v.mcl==MREG)
			continue;
		if (alias(d, dsz, &v, ssize(i)))
			regs[i][0] = 0;
	}
	if (ccloc[0] && mclass(ccloc, &v)!=MREG && alias(d, dsz, &v, ccsz))
		ccloc[0] = 0;
}

/* the instruction writes size bytes to the operand as */
wrote(as, size)
char *as;
{
	register int i;
	struct mref d;

	if ((i = isreg(as)) >= 0) {
		mslot(i);
		kill(mhi, mlo);
		return;
	}
	mclass(as, &d);
	if (d.mcl==MUNK || d.mcl==MIMM) {
		clearreg();
		return;
	}
	memkill(&d, size);
}

/* does the operand as use (part of) the register of slot i? */
overlap(as, i)
char *as;
{
	register int hi, lo;

	opmask(as);
	hi = mhi;
	lo = mlo;
	mslot(i);
	return((hi&mhi) || (lo&mlo));
}

/* from now on the register of slot i holds the same as the operand val */
record(i, val)
char *val;
{
	register char *p, *q;
	int n;
	struct mref v;

	for (p = val, n = 0; *p; p++)
		n++;
	if (n > MAXCPS || i==FPR || i==SPR)
		return;
	mclass(val, &v);
	if (v.mcl==MSTACK || v.mcl==MUNK)
		return;
	opmask(val);
	n = mhi | mlo;
	if (n & (1<<SPR))
		return;
	if (overlap(val, i))
		return;
	p = val;
	q = regs[i];
	while (*q++ = *p++)
		;
}

rmove()
{
	register struct node *p;
	register int r, s;
	int size, v, n;
	char val[LSIZE];
	struct mref m;

	for (p=first.forw; p!=0; p = p->forw) {
	size = opsize(p);
	switch (p->op) {

	case MOV:
	case LDK:
		dualop(p);
		r = isreg(rt1);
		s = isreg(rt2);
		if (rt2[0]==0 || r>=0 && ssize(r)!=size || r>=QUAD
		 || s>=0 && ssize(s)!=size || s>=QUAD) {
			clearreg();
			continue;
		}
		/* the register already holds the value */
		if (r>=0 && r!=FPR && r!=SPR && same(r, s)) {
			p->back->forw = p->forw;
			p->forw->back = p->back;
			redunm++;
			nchange++;
			continue;
		}
		/* clr is shorter than a load of 0, and as ld sets no flags */
		if (p->op==MOV && size!=4 && immval(rt2, &v) && v==0) {
			p->op = CLR;
			p->code = copy(1, rt1);
			nchange++;
			goto clr;
		}
		if (p->op==MOV && s<0 && !(r>=0 && *rt2=='#' && size==1)) {
			repladdr(p, 0);
			dualop(p);
			s = isreg(rt2);
		}
		copystr(val, s>=0 && regs[s][0]? regs[s]: rt2);
		/* a value that uses the destination is lost: keep the source */
		if (r>=0 && s>=0 && overlap(val, r))
			copystr(val, rt2);
		wrote(rt1, size);
		if (r>=0)
			record(r, val);
		else if (s>=0 && regs[s][0]!='#')
			record(s, rt1);
		continue;

	case CLR:
		singop(p);
	clr:
		dualop(p);
		r = isreg(rt1);
		wrote(rt1, size);
		if (r>=0 && ssize(r)==size && size!=4)
			record(r, "#0");
		continue;

	case XOR:
		dualop(p);
		r = isreg(rt1);
		if (r>=0 && ssize(r)==size && equstr(rt1, rt2)) {
			wrote(rt1, size);
			record(r, "#0");
			setcc(rt1, size);
			continue;
		}
	case ADD:
	case SUB:
	case BIC:
	case BIS:
	case MUL:
	case DIV:
		repladdr(p, 0);
	case ASH:
	case SDL:
		dualop(p);
		wrote(rt1, size);
		if (p->op==MUL || p->op==DIV)
			ccloc[0] = 0;
		else
			setcc(rt1, size);
		continue;

	case INC:
		/* inc SP,#n+2 ; push @SP,x  ->  inc SP,#n ; ld @SP,x */
		dualop(p);
		if (p->subop==0 && equstr(rt1, "SP") && p->forw->op==PUSH
		 && (rt2[1]=='%' || rt2[1]>='0' && rt2[1]<='9')
		 && immval(rt2, &n) && pushmov(p, n))
			continue;
	case DEC:
	case COM:
	case NEG:
	case ASR:
	case ASL:
	case SRL:
	case SLL:
		dualop(p);
		wrote(rt1, size);
		setcc(rt1, size);
		continue;

	case SET:
	case RES:
	case SXT:
		/* no flags */
		dualop(p);
		wrote(rt1, size);
		continue;

	case PUSH:
		dualop(p);
		if (!equstr(rt1, "@SP")) {
			clearreg();
			continue;
		}
		repladdr(p, 0);
		wrote("@SP", size);
		continue;

	case POP:
		dualop(p);
		if (!equstr(rt2, "@SP")) {
			clearreg();
			continue;
		}
		wrote(rt1, size);
		continue;

	case TST:
		singop(p);
		repladdr(p, 1);
		singop(p);
		if (ccloc[0] && ccsz==size && equstr(rt1, ccloc)
		 && ccsafe(p->forw, CCZS)) {
			p->back->forw = p->forw;
			p->forw->back = p->back;
			p = p->back;
			nrtst++;
			nchange++;
		} else
			setcc(rt1, size);
		continue;

	case CMP:
		dualop(p);
		if (isreg(rt1) >= 0)
			repladdr(p, 0);
		else if (rt2[0]=='#')
			repladdr(p, 1);
		ccloc[0] = 0;
		continue;

	case BIT:
		repladdr(p, 1);
		ccloc[0] = 0;
		continue;

	case CBR:
		if (p->back->op==TST || p->back->op==CMP) {
			r = fold(p->back, p);
			if (r >= 0 && p->ref && ccsafe(p->forw, CCNONE)
			 && ccsafe(p->ref, CCNONE)) {
				if (r==0) {
					/* never taken */
					p->back->back->forw = p->forw;
					p->forw->back = p->back->back;
					decref(p->ref);
					p = p->back->back;
				} else {
					p->op = JBR;
					p->subop = 0;
					p->back->back->forw = p;
					p->back = p->back->back;
					p = p->back;
				}
				nchange++;
				continue;
			}
		}
		ccloc[0] = 0;
		continue;

/*
 * Lines that are not instructions: register assignments (~foo:=r13) and
 * comments keep what is known.
 */
	case 0:
		if (p->code && p->code[0]!='~' && p->code[0]!='!')
			clearreg();
		continue;

	case JBR:
		redunbr(p);

	default:
		clearreg();
	}
	}
}

/* does the register r hold rt2 already?  s is rt2 as a register, or -1 */
same(r, s)
register r, s;
{
	if (s==r)
		return(1);
	if (regs[r][0] && equstr(regs[r], rt2))
		return(1);
	if (s<0 || regs[s][0]==0)
		return(0);
	if (regs[r][0] && equstr(regs[r], regs[s]))
		return(1);
	return(isreg(regs[s])==r);
}

copystr(to, from)
register char *to, *from;
{
	while (*to++ = *from++)
		;
}

/*
 * p is inc SP,#n, followed by a push: the push becomes a load of the top of
 * the stack.  The flags of the inc are gone, so nothing may use them.
 */
pushmov(p, n)
register struct node *p;
{
	register struct node *q;
	int w;
	char buf[20];

	q = p->forw;
	if (q->subop!=0 && q->subop!=LONG)
		return(0);
	w = q->subop==LONG? 4: 2;
	if (n < w || n > 16)
		return(0);
	dualop(q);
	if (!equstr(rt1, "@SP") || rt2[0]==0)
		return(0);
	/* ld has no memory to memory form, ldl none with a constant */
	if (isreg(rt2) < 0 && !(rt2[0]=='#' && w==2))
		return(0);
	opmask(rt2);
	if (mhi & (1<<SPR))
		return(0);
	if (!ccsafe(q->forw, CCNONE))
		return(0);
	q->op = MOV;
	if (n==w) {
		p->back->forw = q;
		q->back = p->back;
	} else {
		sprintf(buf, "SP,#%%%x", n-w);
		p->code = copy(1, buf);
	}
	redunm++;
	nchange++;
	return(1);
}

/*
 * May the condition codes present at p be looked at later, by anything but
 * the conditions in allow?  Returns 1 if not.
 */
ccsafe(p, allow)
struct node *p;
{
	ccbudget = 300;
	return(ccwalk(p, allow));
}

ccwalk(ap, allow)
struct node *ap;
{
	register struct node *p;
	register char *s;

	for (p = ap; p; p = p->forw) {
		if (--ccbudget < 0)
			return(0);
		switch (p->op) {

		case CBR:
			if ((allow & (1<<p->subop))==0 || p->ref==0
			 || !ccwalk(p->ref, allow))
				return(0);
			continue;

		case JBR:
			if (p->ref==0)
				return(0);
			p = p->ref;
			continue;

		/* cret or a jump table: no flags are passed on */
		case JMP:
			return(1);

		case LABEL:
		case DLABEL:
		case MOV:
		case LDK:
		case CLR:
		case PUSH:
		case POP:
		case SET:
		case RES:
		case SXT:
			continue;

		/* these set the flags anew */
		case CMP:
		case TST:
		case ADD:
		case SUB:
		case BIC:
		case BIS:
		case XOR:
		case COM:
		case NEG:
		case INC:
		case DEC:
		case ASR:
		case ASL:
		case ASH:
		case SDL:
		case SRL:
		case SLL:
		case MUL:
		case DIV:
		case CALL:
		case EROU:
		case END:
			return(1);

		case 0:
			s = p->code;
			if (s==0 || s[0]=='~' || s[0]=='!')
				continue;
			return(0);

		default:
			return(0);
		}
	}
	return(0);
}

/*
 * The compare or test c before the branch p: -> 1 the branch is taken,
 * 0 it is not, -1 unknown.
 */
fold(c, p)
register struct node *c;
struct node *p;
{
	char *a, *b;

	if (c->subop==LONG)
		return(-1);
	if (c->op==TST) {
		singop(c);
		a = findcon(rt1);
		b = "#0";
	} else {
		dualop(c);
		a = findcon(rt1);
		b = findcon(rt2);
	}
	return(compare(p->subop, a, b, opsize(c)));
}

/* the slot of a register of size bytes that holds as */
findrand(as, size)
char *as;
{
	register int i, lo, hi;

	if (size==1) {
		lo = 24;
		hi = NSLOT;
	} else if (size==4) {
		lo = 16;
		hi = 23;		/* not rr14: FP and SP */
	} else {
		lo = 0;
		hi = FPR;
	}
	for (i = lo; i<hi; i++) {
		if (equstr(regs[i], as))
			return(i);
	}
	return(-1);
}

/* the name of the register of slot i */
sname(i, to)
char *to;
{
	if (i < 16)
		sprintf(to, "r%d", i);
	else if (i < 24)
		sprintf(to, "rr%d", 2*(i-16));
	else if (i < 32)
		sprintf(to, "rl%d", i-24);
	else
		sprintf(to, "rh%d", i-32);
}

/*
 * Take a register instead of a memory operand or a constant that it holds:
 * the second operand, or with f the first one (test, cp, bit: not written).
 */
repladdr(p, f)
struct node *p;
{
	register int r, size;
	register char *a;
	struct mref m;
	char name[8], buf[LSIZE];

	dualop(p);
	size = opsize(p);
	a = f? rt1: rt2;
	mclass(a, &m);
	if (m.mcl!=MFRAME && m.mcl!=MSTAT && m.mcl!=MIND
	 && (f || m.mcl!=MIMM))
		return;
	if ((r = findrand(a, size)) < 0)
		return;
	/* mult and div: the source must not be part of the destination */
	if ((p->op==MUL || p->op==DIV) && overlap(rt1, r))
		return;
	sname(r, name);
	if (f) {
		if (rt2[0]) {
			sprintf(buf, ",%s", rt2);
			p->code = copy(2, name, buf);
		} else
			p->code = copy(1, name);
	} else {
		sprintf(buf, ",%s", name);
		p->code = copy(2, rt1, buf);
	}
	nsaddr++;
	nchange++;
}

redunbr(p)
register struct node *p;
{
	register struct node *p1;
	register int c;

	if ((p1 = p->ref) == 0)
		return;
	p1 = nonlab(p1);
	if (p1->op!=TST && p1->op!=CMP)
		return;
	if (p1->forw->op!=CBR || p1->forw->ref==0)
		return;
	c = fold(p1, p1->forw);
	p1 = p1->forw;
	if (c>0 && ccsafe(p1->ref, CCNONE)) {
		nredunj++;
		nchange++;
		decref(p->ref);
		p->ref = p1->ref;
		p->labno = p1->labno;
		p->ref->refc++;
	}
}

/* a constant known to be in the operand as, else as */
char *
findcon(as)
char *as;
{
	register int r;

	if (*as=='#')
		return(as);
	if ((r = isreg(as)) >= 0 && r < NSLOT && regs[r][0]=='#')
		return(regs[r]);
	return(as);
}

/* compare two constants of size bytes as cp does */
compare(oper, cp1, cp2, size)
char *cp1, *cp2;
{
	int v1, v2;
	register unsigned n1, n2;
	register int s1, s2;

	if (!immval(cp1, &v1) || !immval(cp2, &v2))
		return(-1);
	n1 = v1;
	n2 = v2;
	if (size==1) {
		n1 &= 0377;
		n2 &= 0377;
		s1 = n1>127? n1-256: n1;
		s2 = n2>127? n2-256: n2;
	} else {
		s1 = n1;
		s2 = n2;
	}
	switch(oper) {

	case JEQ:
		return(n1 == n2);
	case JNE:
		return(n1 != n2);
	case JLE:
		return(s1 <= s2);
	case JGE:
		return(s1 >= s2);
	case JLT:
		return(s1 < s2);
	case JGT:
		return(s1 > s2);
	case JLO:
		return(n1 < n2);
	case JHI:
		return(n1 > n2);
	case JLOS:
		return(n1 <= n2);
	case JHIS:
		return(n1 >= n2);
	case JPL:
	case JMI:
		n1 -= n2;
		n1 &= size==1? 0200: 0100000;
		return(oper==JMI? n1!=0: n1==0);
	}
	return(-1);
}

equstr(ap1, ap2)
char *ap1, *ap2;
{
	register char *p1, *p2;

	p1 = ap1;
	p2 = ap2;
	do {
		if (*p1++ != *p2)
			return(0);
	} while (*p2++);
	return(1);
}

/* the flags Z and S now describe the operand ap of size bytes */
setcc(ap, size)
char *ap;
{
	register char *p, *p1;
	int n;

	for (p = ap, n = 0; *p; p++)
		n++;
	if (n > MAXCPS) {
		ccloc[0] = 0;
		return;
	}
	ccsz = size;
	p = ap;
	p1 = ccloc;
	while (*p1++ = *p++);
}
