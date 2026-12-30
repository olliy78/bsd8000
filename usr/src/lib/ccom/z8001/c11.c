/*
 *  C compiler, part 2 -- the functions of ../c11.c that write Z8000 code
 *  and differ throughout from the PDP-11 ones: operands, instruction
 *  names, register choice, branches, structure assignment, and the
 *  section directives of the assembler.  Names and order are those of
 *  ../c11.c.
 */
#include "c1.h"

extern int isn;

int	yf0;		/* in a function: sections are switched with $DATA, $CODE */
int	yf1;		/* the next data is global */
int	yf2;		/* a section is open */
int	yf3;		/* pname() printed an offset */
int	yf4;		/* the next branch has no label */
char	modname[] = "c_";	/* module name in the header of the assembler file */

/*
 * Every name of the output goes through here.  c0 gives at most 32
 * characters, the "_" included, which as and ld keep.
 */
prname(s)
char *s;
{
	printf("%s", s);
}

pname(p, flag)
register union tree *p;
register flag;
{
	register i;

loop:
	switch(p->t.op) {

	case LCON:
		if (flag==0 && wregf==0) {
			printf("#%%%lx", p->l.lvalue);
			return;
		}
		if (flag==0 && wregf)
			printf("#%%%x", ((int *)&p->l.lvalue)[0]);
		else
			printf("#%%%x", ((int *)&p->l.lvalue)[1]);
		return;

	case CON:
		printf("#");
		if (bregf)
			p->c.value &= 0377;
		psoct(p->c.value);
		return;

	case FCON:
		printf("L%d", (p->f.value>0? p->f.value: -p->f.value));
		return;

	case NAME:
		yf3 = 0;
		if (flag && p->n.class==REG) {
			flag = 0;
			p->n.nloc++;
		}
		i = p->n.offset;
		if (flag)
			i += 2;
		if (i) {
			yf3 = 1;
			psoct(i);
			if (p->n.class!=OFFS)
				putchar('+');
			if (p->n.class==REG)
				error("Illegal use of register");
		}
		switch(p->n.class) {

		case SOFFS:
		case XOFFS:
			yf3 = 1;
			pbase(p);

		case OFFS:
			if (p->n.regno==14) {
				if (yf3)
					printf("(FP)");
				else
					printf("@FP");
				return;
			}
			if (yf3)
				printf("(r%d)", zreg(p->n.regno));
			else
				printf("@r%d", zreg(p->n.regno));
			return;

		case EXTERN:
		case STATIC:
			pbase(p);
			return;

		case REG:
			preg(p, p->n.nloc);
			return;

		}
		error("Compiler error: pname");
		return;

	case AMPER:
		putchar('#');
		p = p->t.tr1;
		if (p->t.op==NAME && p->n.class==REG)
			error("Illegal use of register");
		goto loop;

	case STAR:
		p = p->t.tr1;
		if (!zf8 && p->n.class!=OFFS) {
			putchar('@');
			wregf = 1;
		} else
			zf8 = 0;
		if (p->n.class==REG)
			goto loop;
		if (p->n.class==OFFS)
			goto loop;
		error("Illegal indirection");
		goto loop;

	}
	error("compiler error: bad pname");
}

pbase(p)
register union tree *p;
{

	if (p->n.class==SOFFS || p->n.class==STATIC)
		printf("L%d", p->n.nloc);
	else
		prname(p->x.name);
}

dcalc(p, nrleft)
register union tree *p;
{
	register union tree *p1;

	if (p==NULL)
		return(0);
	switch (p->t.op) {

	case NAME:
		if (p->n.class==REG)
			return(9);

	case FCON:
	case AMPER:
		return(12);

	case LCON:
		return(11);

	case CON:
		if (p->c.value==0)
			return(4);
		if (p->c.value>0) {
			if (p->c.value<16)
				return(5);
			if (p->c.value==16)
				return(6);
			if (p->c.value<33)
				return(7);
			return(8);
		}
		return(12);

	case STAR:
		p1 = p->t.tr1;
		if (p1->t.op==NAME && p1->n.class==REG)
			return(9);
		if (p1->t.op==NAME && p1->n.class==OFFS)
			return(12);
	}
	if (ISLNG(p->t.type))
		nrleft--;
	return(p->t.degree <= nrleft? 20: 24);
}

/*
 * fl: floating point.  An entry starting with '!' only suppresses the label
 * of the next branch; a mnemonic starting with 'm' gets a 't' appended for
 * integers; t/x/o/an operators leave the flags the signed branches need to
 * fix up (zf4).
 */
prins(op, fl, c, itable)
struct instab *itable;
{
	register struct instab *insp;
	register char *ip;

	for (insp=itable; insp->iop != 0; insp++) {
		if (insp->iop == op) {
			ip = c? insp->str2: insp->str1;
			if (ip==0)
				break;
			if (*ip=='!') {
				yf4++;
				return;
			}
			printf("%s", ip);
			if (*ip=='m' && !fl)
				putchar('t');
			if (*ip=='t' || *ip=='x' || *ip=='o' || (*ip=='a' && ip[1]=='n'))
				zf4 = 1;
			return;
		}
	}
	error("No match' for op %d", op);
}

/* the kind of register that holds a value of the type of t: 'f', 'l' or 0 (word) */
regkind(t)
register union tree *t;
{

	if ((opdope[t->t.op]&RELAT)!=0)
		t = t->t.tr1;
	if (t->t.type==FLOAT || t->t.type==DOUBLE) {
		nstack = 1;
		return(isfloat(t));
	}
	if (ISLNG(t->t.type))
		return('l');
	return(0);
}

oddreg(t, reg)
register union tree *t;
register reg;
{
	register c;

	if ((c = regkind(t))!='f') {
		switch(t->t.op) {
		case PTOI:
		case TIMES:
		case DIVIDE:
		case MOD:
		case ASTIMES:
		case ASDIV:
		case ASMOD:
			if (ISLNG(t->t.type)) {
				if (reg>2) {
					regover();
					return(0);
				}
				if (reg || t->t.op==MOD || t->t.op==ASMOD)
					return(4);
				return(0);
			} else
				return((reg+1)|1);
		}
	}
	if (c=='l' || t->t.op==ITOF || t->t.op==LTOF || t->t.op==FTOI)
		return((reg+1) & ~01);
	return(reg);
}

/*
 * zf4 (set by the code tables) selects the signed compare fixups (jp pl,
 * jp mi after the compare).
 */
branch(lbl, aop, c)
{
	register op, k;

	if (op=aop) {
		if (zf4) {
			zf4 = 0;
			if (op>200)
				k = op-200;
			else
				k = op;
			if (k==GREAT && !c || k==LESSEQ && c) {
				printf("jp	eq	L%d\n", isn);
				printf("jp	pl	L%d\n", lbl);
				printf("L%d:\n", isn++);
				return;
			}
			if (k==LESSEQ && !c || k==GREAT && c) {
				printf("jp	mi	L%d\n", lbl);
				printf("jp	eq");
			} else if (k==GREATEQ && !c || k==LESS && c)
				printf("jp	pl");
			else if (k==LESS && !c || k==GREATEQ && c)
				printf("jp	mi");
			else
				prins(op, 0, c, branchtab);
		} else
			prins(op, 0, c, branchtab);
	} else
		printf("jp");
	if (yf4)
		yf4 = 0;
	else
		printf("\tL%d\n", lbl);
}

/*
 * The function result buffer is in the BSS section, the block copy is one
 * ldir, the address of a structure result is returned in r2.
 */
strasg(atp)
union tree *atp;
{
	register union tree *tp;
	register nwords;

	nwords = atp->F.mask/sizeof(int);
	tp = atp->t.tr1;
	while (tp->t.op == SEQNC) {
		rcexpr(tp->t.tr1, efftab, 0);
		tp = tp->t.tr2;
	}
	if (tp->t.op != ASSIGN) {
		if (tp->t.op==RFORCE) {	/* function return */
			if (sfuncr.nloc==0) {
				sfuncr.nloc = isn++;
				secbss();
				printf("L%d:\n$REL	$+%%%x\n", sfuncr.nloc, nwords*sizeof(int));
				fptail();
			}
			atp->t.tr1 = tnode(ASSIGN, STRUCT, (union tree *)&sfuncr, tp->t.tr1);
			strasg(atp);
			printf("ld	r2,#L%d\n", sfuncr.nloc);
			return;
		}
		if (tp->t.op==CALL) {
			rcexpr(tp, efftab, 0);
			return;
		}
		error("Illegal structure operation");
		return;
	}
	tp->t.tr2 = strfunc(tp->t.tr2);
	if (nwords==1)
		paint(tp, INT);
	else if (nwords==sizeof(int))
		paint(tp, LONG);
	else {
		if (tp->t.tr1->t.op!=NAME && tp->t.tr1->t.op!=STAR
		 || tp->t.tr2->t.op!=NAME && tp->t.tr2->t.op!=STAR) {
			error("unimplemented structure assignment");
			return;
		}
		tp->t.tr1 = tnode(AMPER, STRUCT+PTR, tp->t.tr1, TNULL);
		tp->t.tr2 = tnode(AMPER, STRUCT+PTR, tp->t.tr2, TNULL);
		tp->t.op = STRSET;
		tp->t.type = STRUCT+PTR;
		tp = optim(tp);
		rcexpr(tp, efftab, 0);
		printf("ld	r0,#%%%x\n", nwords);
		printf("ldir	@r2,@r3,r0\n");
		return;
	}
	rcexpr(tp, efftab, 0);
}

/*
 * The section directives of the assembler.
 */
secbss()
{
	if (yf0)
		printf("$DATA\n$SECTION BSS_B\nI\n");
	else {
		printf("$SECTION BSS_B\nI\n");
		yf1 = 0;
	}
	yf2 = 1;
}

fphead()
{
	if (yf0)
		printf("$DATA\n$SECTION %s_d\nI\n", modname);
	else if (yf2) {
		printf("$SDEFAULT\n");
		yf2 = 0;
	}
	if (!yf0) {
		if (yf1)
			printf("G\n");
		else
			printf("I\n");
	}
	yf1 = 0;
}

fptail()
{
	if (yf0)
		printf("$CODE\n");
	else if (yf2)
		printf("$SDEFAULT\n");
	yf2 = 0;
}
