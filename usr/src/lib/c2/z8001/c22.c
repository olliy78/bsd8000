/*
 * C object code improver-- third part, for the Z8001: the branches (djnz,
 * jr, the length of instructions) and what ../c21.c has for the flow
 * optimisation.  Separate from c21.c because the assembler of the first
 * compiler has a small symbol table.
 */

#include "c2.h"

#define	SPR	15		/* r15 = SP */

extern char	rt1[], rt2[];	/* operands of the instruction, see c21.c */

jumpsw()
{
	register struct node *p, *p1;
	register t;
	register struct node *tp;
	int nj;

	t = 0;
	nj = 0;
	for (p=first.forw; p!=0; p = p->forw)
		p->refc = ++t;
	for (p=first.forw; p!=0; p = p1) {
		p1 = p->forw;
		if (p->op == CBR && p1->op==JBR && p->ref && p1->ref
		 && abs(p->refc - p->ref->refc) > abs(p1->refc - p1->ref->refc)) {
			if (p->ref==p1->ref)
				continue;
			p->subop = revbr[p->subop];
			tp = p1->ref;
			p1->ref = p->ref;
			p->ref = tp;
			t = p1->labno;
			p1->labno = p->labno;
			p->labno = t;
			nrevbr++;
			nj++;
		}
	}
	return(nj);
}

/*
 * dec rN ; jp ne,L  ->  djnz rN,L  for a short backward branch.  djnz sets
 * no flags.
 */
addsob()
{
	register struct node *p, *p1;

	for (p = &first; (p1 = p->forw)!=0; p = p1) {
		if (p->op!=DEC || p->subop!=0 || p1->op!=CBR || p1->subop!=JNE
		 || p1->ref==0)
			continue;
		dualop(p);
		if (isreg(rt1) < 0 || isreg(rt1) >= SPR
		 || rt2[0] && !equstr(rt2, "#1") && !equstr(rt2, "#%1"))
			continue;
		if (toofar(p1, 1))
			continue;
		if (!ccsafe(p1->forw, CCNONE) || !ccsafe(p1->ref, CCNONE))
			continue;
		dualop(p);
		p->code = copy(1, rt1);
		p->labno = p1->labno;
		p->op = SOB;
		p->subop = 0;
		p1->forw->back = p;
		p->forw = p1->forw;
		p1 = p->forw;
		nsob++;
	}
}

/*
 * Is the target of the branch p too far for jr or djnz (-254 to +256
 * bytes)?  The lengths are upper bounds.  back: only backwards.
 */
#define	REACH	240

toofar(p, back)
struct node *p;
{
	register struct node *p1;
	register int len;

	len = ilen(p);
	for (p1 = p->back; p1 && len < REACH; p1 = p1->back) {
		len += ilen(p1);
		if (p1 == p->ref)
			return(len >= REACH);
	}
	if (back)
		return(1);
	len = 0;
	for (p1 = p->forw; p1 && len < REACH; p1 = p1->forw) {
		if (p1 == p->ref)
			return(0);
		len += ilen(p1);
	}
	return(1);
}

/* jp -> jr where the target is near */
shortjmp()
{
	register struct node *p;

	for (p = first.forw; p!=0; p = p->forw) {
		p->shrt = 0;
		if ((p->op==JBR || p->op==CBR) && p->ref && !toofar(p, 0))
			p->shrt = 1;
	}
}

/* an upper bound of the length of an instruction in bytes */
ilen(p)
register struct node *p;
{
	register char *s;
	register int n;

	switch (p->op) {
	case LABEL:
	case DLABEL:
	case EROU:
	case END:
		return(0);

	case CBR:
	case JBR:
	case JMP:
	case CALL:
	case JSW:
		return(4);

	case SOB:
	case LDK:
		return(2);

	case 0:
		s = p->code;
		if (s==0 || s[0]=='~' || s[0]=='!')
			return(0);
		/* floating point */
		if (s[0]=='f')
			return(8);
		/* anything else may be data of any length */
		return(REACH);

	case ASR:
	case ASL:
	case ASH:
	case SDL:
	case SRL:
	case SLL:
		return(4);

	default:
		dualop(p);
		n = 2;
		n += adrlen(rt1, opsize(p));
		n += adrlen(rt2, opsize(p));
		return(n);
	}
}

/* the extension words of an operand */
adrlen(s, size)
register char *s;
{
	if (*s == 0 || *s == '@' || isreg(s) >= 0)
		return(0);
	if (*s == '#' && size==4)
		return(4);
	return(2);
}

abs(x)
register int x;
{
	return(x<0? -x: x);
}

equop(ap1, p2)
struct node *ap1, *p2;
{
	register char *cp1, *cp2;
	register struct node *p1;

	p1 = ap1;
	if (p1->op!=p2->op || p1->subop!=p2->subop)
		return(0);
	/* lines that are not instructions are never joined */
	if (p1->op==0 || p1->op>0 && p1->op<MOV)
		return(0);
	cp1 = p1->code;
	cp2 = p2->code;
	if (cp1==0 && cp2==0)
		return(1);
	if (cp1==0 || cp2==0)
		return(0);
	while (*cp1 == *cp2++)
		if (*cp1++ == 0)
			return(1);
	return(0);
}

decref(p)
register struct node *p;
{
	if (--p->refc <= 0) {
		nrlab++;
		p->back->forw = p->forw;
		p->forw->back = p->back;
	}
}

struct node *
nonlab(p)
register struct node *p;
{
	CHECK(10);
	while (p && p->op==LABEL)
		p = p->forw;
	return(p);
}

char *
alloc(n)
register n;
{
	register char *p;

#define round(a,b) ((((a)+(b)-1)/(b))*(b))
	n=round(n,sizeof(char *));
	if (alasta+n < alastr) {
		p = alasta;
		alasta += n;
		return(p);
	}
	if (lasta+n >= lastr) {
		if (sbrk(2000) == (char *)-1) {
			fprintf(stderr, "C Optimizer: out of space\n");
			exit(1);
		}
		lastr += 2000;
	}
	p = lasta;
	lasta += n;
	return(p);
}

clearreg()
{
	register int i;

	for (i=0; i<NSLOT; i++)
		regs[i][0] = '\0';
	ccloc[0] = 0;
}

singop(ap)
struct node *ap;
{
	register char *p1, *p2;

	p1 = ap->code;
	p2 = rt1;
	if (p1)
		while (*p2++ = *p1++);
	else
		*p2 = 0;
	rt2[0] = 0;
}


dualop(ap)
struct node *ap;
{
	register char *p1, *p2;
	register struct node *p;

	p = ap;
	p1 = p->code;
	p2 = rt1;
	rt2[0] = 0;
	if (p1==0) {
		*p2 = 0;
		return;
	}
	while (*p1 && *p1!=',')
		*p2++ = *p1++;
	*p2++ = 0;
	p2 = rt2;
	*p2 = 0;
	if (*p1++ !=',')
		return;
	while (*p1==' ' || *p1=='\t')
		p1++;
	while (*p2++ = *p1++)
		;
}

check()
{
	register struct node *p, *lp;
	register count;

	lp = &first;
	count = 0;
	for (p=first.forw; p!=0; p = p->forw) {
		if (++count > 10000)
			abort(0);
		if (p->back != lp)
			abort(1);
		lp = p;
	}
}
