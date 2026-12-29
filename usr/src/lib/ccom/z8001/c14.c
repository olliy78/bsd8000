/*
 * C code generator, Z8001: the bytes.  New file.
 *
 * The PDP-11 sign-extends a byte when it loads it into a register; the
 * Z8000 does not.  extchar() runs over each expression as c0 wrote it,
 * before optim(), and makes the extension explicit: a value of type char in
 * a register has an undefined high byte, and where it is used as a word an
 * ITOC (sign, type INT) or UTOC (zero, type UNSIGN) node extends it.  Byte
 * operands stay as they are where the byte instructions give the same
 * result: stores, truth tests, comparisons with a byte or a small constant.
 * Register variables of type char hold the extended value and are treated
 * as int (unsigned).  /= %= and >>= of a byte in memory are library calls.
 * simplify() is for statements that do not fit into the registers.
 */
#include "c1.h"

#define	SBYTE	1	/* signed char */
#define	UBYTE	2	/* unsigned char */

bytetype(t)
{
	if (t==CHAR)
		return(SBYTE);
	if (t==UNCHAR)
		return(UBYTE);
	return(0);
}

isregn(p)
register union tree *p;
{
	return(p->t.op==NAME && p->n.class==REG);
}

isstep(op)
{
	return(op==INCBEF || op==DECBEF || op==INCAFT || op==DECAFT);
}

/*
 * The kind of byte value of an expression as c0 wrote it: its high byte in
 * a register is undefined.
 */
bytekind(p)
register union tree *p;
{
	register op;

	op = p->t.op;
	while (op==SEQNC) {
		p = p->t.tr2;
		op = p->t.op;
	}
	if (op==0)
		return(0);
	if (op>=ASPLUS && op<=ASSIGN || isstep(op))
		p = p->t.tr1;
	if (isregn(p))
		return(0);
	return(bytetype(p->t.type));
}

/* extend a byte value of kind k to a word */
union tree *
extend(k, p)
register union tree *p;
{
	register v;

	if (p->t.op==CON) {
		v = p->c.value & 0377;
		if (k==UBYTE)
			return(tconst(v, UNSIGN));
		if (v > 127)
			v -= 256;
		return(tconst(v, INT));
	}
	if (k==UBYTE)
		return(tnode(UTOC, UNSIGN, p, TNULL));
	return(tnode(ITOC, INT, p, TNULL));
}

union tree *
value(k, p)
union tree *p;
{
	if (k)
		return(extend(k, p));
	return(p);
}

/* a byte that can be an operand of cpb and testb as it is */
rawleaf(p)
register union tree *p;
{
	return(p->t.op==STAR || p->t.op==NAME && p->n.class!=REG);
}

rawcmp(p, k, q, kq)
union tree *p, *q;
{
	register v;

	if (k==0 || !rawleaf(p))
		return(0);
	if (kq)
		return(k==kq && rawleaf(q));
	if (q->t.op!=CON)
		return(0);
	v = q->c.value;
	if (k==UBYTE)
		return(v>=0 && v<=255);
	return(v>= -128 && v<=127);
}

/* an expression whose truth is tested */
union tree *
truth(p)
register union tree *p;
{
	register k;

	k = bytekind(p);
	p = extchar(p, 1);
	if (k==0)
		return(p);
	if (rawleaf(p))
		return(tnode(NEQUAL, INT, p, tconst(0, INT)));
	return(extend(k, p));
}

/*
 * ++, -- and op= on a register variable of type char: the register keeps
 * the extended value.
 */
union tree *
regstore(p, k, used)
register union tree *p;
{
	register union tree *l, *b;
	register op;
	int type;

	op = p->t.op;
	l = p->t.tr1;
	type = k==SBYTE? INT: UNSIGN;
	if (op==ASSIGN) {
		p->t.tr2 = extend(k, extchar(p->t.tr2, 1));
		p->t.tr1 = extchar(l, 1);
		p->t.type = type;
		return(p);
	}
	if (isstep(op)) {
		b = tnode(op==INCBEF||op==INCAFT? PLUS: MINUS, type, ncopy(l), p->t.tr2);
		b = tnode(ASSIGN, type, extchar(l, 1), extend(k, extchar(b, 1)));
		if (used && (op==INCAFT || op==DECAFT))
			return(extend(k, tnode(op==INCAFT? MINUS: PLUS, type, b,
			    tconst(p->t.tr2->c.value, INT))));
		return(b);
	}
	if (k==UBYTE || uns(p->t.tr2))
		b = tnode(op-ASPLUS+PLUS, UNSIGN, ncopy(l), p->t.tr2);
	else
		b = tnode(op-ASPLUS+PLUS, INT, ncopy(l), p->t.tr2);
	b = extchar(b, 1);
	return(tnode(ASSIGN, type, extchar(l, 1), extend(k, b)));
}

/* the arguments of a call */
union tree *
extargs(p)
register union tree *p;
{
	register k;

	if (p->t.op==COMMA) {
		p->t.tr1 = extargs(p->t.tr1);
		p->t.tr2 = extargs(p->t.tr2);
		return(p);
	}
	k = bytekind(p);
	return(value(k, extchar(p, 1)));
}

/*
 * used: the value of the expression is wanted
 */
union tree *
extchar(p, used)
register union tree *p;
{
	register union tree *q;
	register op;
	int dope, kl, kr, k;
	char *name;

	if (p==0 || (op = p->t.op)==0)
		return(p);
	dope = opdope[op];
	switch (op) {

	case NAME:
		if (p->n.class==REG && bytetype(p->t.type))
			p->t.type = p->t.type==CHAR? INT: UNSIGN;
	case CON:
	case LCON:
	case FCON:
		break;

	case STRASG:
	case FSEL:
	case AMPER:
	case STAR:
	case INIT:
		p->t.tr1 = extchar(p->t.tr1, 1);
		break;

	case RFORCE:
		/* the caller of a function that returns char extends the value */
		k = bytekind(p->t.tr1);
		p->t.tr1 = extchar(p->t.tr1, 1);
		if (!bytetype(p->t.type))
			p->t.tr1 = value(k, p->t.tr1);
		break;

	case EXCLA:
		p->t.tr1 = truth(p->t.tr1);
		break;

	case LOGAND:
	case LOGOR:
		p->t.tr1 = truth(p->t.tr1);
		p->t.tr2 = truth(p->t.tr2);
		break;

	case QUEST:
		p->t.tr1 = truth(p->t.tr1);
		q = p->t.tr2;
		kl = bytekind(q->t.tr1);
		kr = bytekind(q->t.tr2);
		q->t.tr1 = value(kl, extchar(q->t.tr1, used));
		q->t.tr2 = value(kr, extchar(q->t.tr2, used));
		if (bytetype(q->t.type))
			q->t.type = p->t.type = q->t.type==CHAR? INT: UNSIGN;
		break;

	case SEQNC:
		p->t.tr1 = extchar(p->t.tr1, 0);
		p->t.tr2 = extchar(p->t.tr2, used);
		break;

	case CALL:
		p->t.tr1 = extchar(p->t.tr1, 1);
		if (p->t.tr2->t.op)
			p->t.tr2 = extargs(p->t.tr2);
		break;

	case ITOC:
		p->t.tr1 = extchar(p->t.tr1, 1);
		if (p->t.type==UNSIGN || p->t.type==UNCHAR)
			p->t.op = UTOC;
		break;

	case ITOF:
	case LTOF:
		k = bytekind(p->t.tr1);
		p->t.tr1 = value(k, extchar(p->t.tr1, 1));
		break;

	case LTOI:
		p->t.tr1 = extchar(p->t.tr1, 1);
		/* the value is the low word; who uses the byte extends it */
		if (bytetype(p->t.type))
			p->t.type = INT;
		break;

	default:
		if (op>=ASPLUS && op<=ASSIGN || isstep(op)) {
			q = p->t.tr1;
			kl = bytetype(q->t.type);
			if (kl && isregn(q))
				return(regstore(p, kl, used));
			kr = bytekind(p->t.tr2);
			p->t.tr1 = extchar(q, 1);
			p->t.tr2 = extchar(p->t.tr2, 1);
			if (op!=ASSIGN || !kl)
				p->t.tr2 = value(kr, p->t.tr2);
			/* the code tables have no extension before / % >> of a byte in memory */
			if (kl && (op==ASDIV || op==ASMOD || op==ASRSH)) {
				if (op==ASRSH)
					name = kl==UBYTE? "_ushrb": uns(p->t.tr2)? "_sushrb": "_sshrb";
				else if (kl==UBYTE)
					name = op==ASMOD? "_uremb": "_udivb";
				else if (uns(p->t.tr2))
					name = op==ASMOD? "_suremb": "_sudivb";
				else
					name = op==ASMOD? "_sremb": "_sdivb";
				return(libcall(name, kl==UBYTE||uns(p->t.tr2)? UNSIGN: INT,
				    tnode(AMPER, p->t.tr1->t.type+PTR, p->t.tr1, TNULL), p->t.tr2));
			}
			break;
		}
		if ((dope&BINARY)==0) {
			k = bytekind(p->t.tr1);
			p->t.tr1 = value(k, extchar(p->t.tr1, 1));
			break;
		}
		kl = bytekind(p->t.tr1);
		kr = bytekind(p->t.tr2);
		p->t.tr1 = extchar(p->t.tr1, 1);
		p->t.tr2 = extchar(p->t.tr2, 1);
		if ((dope&RELAT)==0 ||
		    !rawcmp(p->t.tr1, kl, p->t.tr2, kr) && !rawcmp(p->t.tr2, kr, p->t.tr1, kl)) {
			p->t.tr1 = value(kl, p->t.tr1);
			p->t.tr2 = value(kr, p->t.tr2);
		}
		break;
	}
	return(p);
}

/*
 * A statement did not fit into the registers: a long a op= b, where a is in
 * memory and may be evaluated twice, becomes a = a op b.
 */
simplify(p)
register union tree *p;
{
	register op;

	if (p==0 || (op = p->t.op)==0 || opdope[op]&LEAF)
		return;
	if (ISLNG(p->t.type) && !sideeffects(p->t.tr1)
	 && (op==ASPLUS || op==ASMINUS || op==ASAND || op==ASOR
	  || op==ASXOR || op==ASLSH || op==ASRSH)) {
		p->t.tr2 = tnode(op-ASPLUS+PLUS, p->t.type, treecopy(p->t.tr1), p->t.tr2);
		p->t.op = ASSIGN;
	}
	simplify(p->t.tr1);
	if (opdope[op]&BINARY || op==FSEL)
		simplify(p->t.tr2);
}

/* the value of a constant operand; wide: of a long comparison */
static long
cvalue(p, wide)
register union tree *p;
{
	if (p->t.op==LCON)
		return(p->l.lvalue);
	if (p->t.op==ITOL)
		p = p->t.tr1;
	if (uns(p))
		return((long)p->c.value & 0177777L);
	return((long)p->c.value);
}

/*
 * A comparison of two constants: cp takes no immediate first operand, so it
 * is computed here.  Returns 0 when t is something else.
 */
union tree *
constrel(t)
register union tree *t;
{
	register union tree *a, *b;
	register r;
	int wide;
	long x, y;

	a = t->t.tr1;
	b = t->t.tr2;
	if (!(a->t.op==LCON || isconstant(a)) || !(b->t.op==LCON || isconstant(b)))
		return(TNULL);
	wide = ISLNG(a->t.type) || ISLNG(b->t.type);
	x = cvalue(a, wide);
	y = cvalue(b, wide);
	/* unsigned order: the sign bit counts the other way */
	if (t->t.op>=LESSEQP) {
		x += 020000000000L;
		y += 020000000000L;
	}
	switch (t->t.op) {

	case EQUAL:
		r = x==y;
		break;

	case NEQUAL:
		r = x!=y;
		break;

	case LESSEQ:
	case LESSEQP:
		r = x<=y;
		break;

	case LESS:
	case LESSP:
		r = x<y;
		break;

	case GREATEQ:
	case GREATQP:
		r = x>=y;
		break;

	default:
		r = x>y;
		break;
	}
	return(tconst(r, INT));
}
