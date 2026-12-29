/*
 *  C compiler, part 2 -- code generation for the Z8001.
 *
 * The functions of ../c10.c that are machine code generation and differ
 * throughout for the Z8000: rcexpr(), cexpr() (the expansion of the code
 * tables of table.s), comarg(), doinit(), movreg() and what they need.
 * Names and order are those of ../c10.c.  The Z8000 specifics are those of
 * the c1 of MUTOS-plus (see doc/from_mutos8k.md).
 */
#include "c1.h"

extern int isn;
extern int nreg;

struct	table	*cregtab;
struct	ftconst	fptab[NFPOOL];	/* floating constants already written */
int	nfpool;
int	zf1, zf2;		/* a call result needs an even (odd) register */
int	rlused, zf4, wregf, bregf, lregf, zf8, zf9;

/*
 * Given a tree, a code table, and a register,
 * produce code to evaluate the tree with the appropriate table.
 * Registers reg and upcan be used.
 * If there is a value, it is desired that it appear in reg.
 * The routine returns the register in which the value actually appears.
 * This routine must work or there is an error.
 * If the table called for is cctab, sptab, or efftab,
 * and tree can't be done using the called-for table,
 * another try is made.
 * If the tree can't be compiled using cctab, regtab is
 * used and a "test" instruction is produced.
 * If the tree can't be compiled using sptab,
 * regtab is used and the register is pushed on the stack.
 * If the tree can't be compiled using efftab,
 * just use regtab.
 * Regtab must succeed or an "op not found" error results.
 *
 * A number of special cases are recognized, and
 * there is an interaction with the optimizer routines.
 */
rcexpr(atree, atable, reg)
union tree *atree;
struct table *atable;
{
	register r, nsav;
	register union tree *tree, *p;
	register struct table *table;
	union tree *q;
	int modf, nargs, recurf, bit, rr, dope;

	nsav = 0;
	table = atable;
	recurf = 0;
	if (reg<0) {
		recurf++;
		reg = ~reg;
		if (reg>=020) {
			reg -= 020;
			recurf++;
		}
	}
again:
	if((tree=atree)==0)
		return(0);
	if (tree->t.type==VOID) {
		if (table!=efftab)
			error("Illegal use of void");
		tree->t.type = INT;
	}
	/*
	 * fieldselect(...) : in efftab mode,
	 * ignore the select, otherwise
	 * do the shift and mask.
	 */
	if (tree->t.op == FSELT) {
		if (table==efftab)
			atree = tree = tree->t.tr1;
		else {
			tree->t.op = FSEL;
			atree = tree = optim(tree);
		}
	}
	switch (tree->t.op)  {

	/*
	 * Structure assignments
	 */
	case STRASG:
		strasg(tree);
		return(0);

	/*
	 * An initializing expression
	 */
	case INIT:
		tree = optim(tree);
		doinit(tree->t.type, tree->t.tr1);
		return(0);

	/*
	 * Put the value of an expression in r0,
	 * for a switch or a return
	 */
	case RFORCE:
		r = tree->t.type;
		if (r != tree->t.tr1->t.type && (r==FLOAT || r==DOUBLE)) {
			printf("fclr\tf0\n");
			return(0);
		}
		tree = tree->t.tr1;
		if((r=rcexpr(tree, regtab, reg)) != 0)
			movreg(r, 0, tree);
		return(0);

	/*
	 * sequential execution
	 */
	case SEQNC:
		rcexpr(tree->t.tr1, efftab, reg);
		atree = tree = tree->t.tr2;
		goto again;

	/*
	 * The Z8000 has no 16 by 16 bit unsigned division: these
	 * operators are calls of library routines, as the long ones of
	 * the PDP-11 are.
	 */
	case UDIV:
	case UMOD:
	case ULDIV:
	case ULMOD:
	case ULTOF:
	case ASUDIV:
	case ASUMOD:
	case ULASDIV:
	case ULASMOD:
	case LTIMES:
	case LDIV:
	case LMOD:
	case LASTIMES:
	case LASDIV:
	case LASMOD:
	case ULTIMES:
	case ULASTIMES:
		atree = tree = libop(tree);
		goto again;

	/*
	 * Handle a subroutine call. It has to be done
	 * here because if cexpr got called twice, the
	 * arguments might be compiled twice.
	 * The live registers 0..reg-1 are pushed first
	 * (and floating registers, if any) and popped after the call.
	 */
	case CALL:
		r = 0;
		if (ISLNG(tree->t.type) && reg>1 || reg>0) {
			for (; r<reg; r++) {
				printf("push\t@SP,r%d\n", zreg(r));
				if (nfloat) {
					printf("dec\tSP,#8\nfldd\t@SP,f%d\n", r);
					nsav++;
				}
			}
			r = 0;
		}
		nargs = 0;
		modf = 0;
		if (tree->t.tr1->t.op!=NAME || tree->t.tr1->n.class!=EXTERN)
			nargs++;
		tree = tree->t.tr2;
		if(tree->t.op) {
			while (tree->t.op==COMMA) {
				r += comarg(tree->t.tr2, &modf);
				tree = tree->t.tr1;
				nargs++;
			}
			r += comarg(tree, &modf);
			nargs++;
		}
		tree = atree;
		tree->t.op = CALL2;
		tree->t.tr2 = 0;
		if (rcexpr(tree, regtab, 0)<0)
			error("compiler botch: call");
		popstk(r);
		if (ISLNG(tree->t.type) && reg>1 || reg>0) {
			r = reg-1;
			if (ISLNG(tree->t.type) || zf1) {
				reg = (reg+1) & ~1;
				zf1 = 0;
			} else if (zf2) {
				reg = (reg+1) | 1;
				zf2 = 0;
			}
			movreg(0, reg, tree);
			for (; r>=0; r--) {
				if (nsav)
					printf("fldd\tf%d,@SP\ninc\tSP,#8\n", r);
				printf("pop\tr%d,@SP\n", zreg(r));
			}
			nsav = 0;
		}
		if (table==efftab || table==regtab)
			return(reg);
		r = reg;
		goto fixup;

	/*
	 * Longs need special treatment: the count of a shift is an int.
	 */
	case ASLSH:
	case LSHIFT:
	case RSHIFT:
	case ASRSH:
	case ULSH:
	case ASULSH:
	case ZRSH:
	case ASZRSH:
		if (ISLNG(tree->t.type)) {
			if (tree->t.tr2->t.op==ITOL)
				tree->t.tr2 = tree->t.tr2->t.tr1;
			else
				tree->t.tr2 = optim(tnode(LTOI,INT,tree->t.tr2,TNULL));
		}
		break;

	/*
	 * Try to change * to shift.
	 */
	case TIMES:
	case ASTIMES:
		dope = tree->t.op;
		tree = pow2(tree);
		if (tree->t.op!=dope)
			goto again;
		break;

	/*
	 * x | single-bit constant (x &~ bit) is turned into a
	 * bit set / reset operation.
	 */
	case OR:
	case ASOR:
		if (tree->t.tr2->t.op==CON && !ISLNG(tree->t.type)) {
			bit = bitnum(tree->t.tr2->c.value);
			if (bit>=0) {
	setbit:
				tree = bitop(tree, bit);
			}
		}
		break;

	case AND:
	case ASAND:
		if (tree->t.tr2->t.op==CON && !ISLNG(tree->t.type)) {
			bit = bitnum(~tree->t.tr2->c.value);
			if (bit<0)
				break;
			goto setbit;
		}
		break;
	}
	/*
	 * STAR operands that are not register names are
	 * evaluated into a register first, and replaced by a STAR of
	 * that register.
	 */
	p = tree;
	dope = opdope[tree->t.op];
	if ((dope&LEAF)==0) {
		if (p->t.tr1->t.op==STAR) {
			q = p->t.tr1;
			if (!(opdope[q->t.tr1->t.op]&LEAF) || q->t.tr1->n.class!=REG) {
				rr = rcexpr(tnode(LOAD, q->t.tr1->t.type, q->t.tr1, TNULL), regtab, reg);
				q->t.tr1 = regnode(REG, q->t.type+PTR, rr);
				reg = rr+1;
			}
		}
		if (dope&BINARY) {
			q = tree->t.tr2;
			if (q->t.op==STAR) {
				if (!(opdope[q->t.tr1->t.op]&LEAF) || q->t.tr1->n.class!=REG) {
					rr = rcexpr(tnode(LOAD, q->t.tr1->t.type, q->t.tr1, TNULL), regtab, reg);
					q->t.tr1 = regnode(REG, q->t.type+PTR, rr);
					reg = rr+1;
				}
			}
		}
	}
	atree = tree = p;
	/*
	 * Try to find postfix ++ and -- operators that can be
	 * pulled out and done after the rest of the expression
	 * (not inside the expansion of a code table).
	 */
	if (table!=cctab && table!=cregtab && recurf<2 && !zf9
	 && (opdope[tree->t.op]&LEAF)==0) {
		if (r=delay(&atree, table, reg)) {
			tree = atree;
			table = efftab;
			reg = r-1;
		}
	}
	/*
	 * Basically, try to reorder the computation
	 * so  reg = x+y  is done as  reg = x; reg += y
	 */
	if (recurf==0 && reorder(&atree, table, reg)) {
		if (table==cctab && atree->t.op==NAME)
			return(reg);
	}
	tree = atree;
	if (table==efftab && tree->t.op==NAME)
		return(reg);
	if ((r=cexpr(tree, table, reg))>=-2)
		return(r);
	if (table!=regtab && (table!=cctab||(opdope[tree->t.op]&RELAT)==0)) {
		rlused = 0;
		if((r=cexpr(tree, regtab, reg))>=-2) {
	fixup:
			/* a call: the last byte register was that of an argument */
			if (tree->t.op==CALL || tree->t.op==CALL2)
				rlused = 0;
			modf = regkind(tree);
			if (table==sptab) {
				if (modf=='f') {
					printf("dec\tSP,#8\nfldd\t@SP,f%d\n", r);
					nfloat++;
				} else {
					printf("push");
					if (modf)
						putchar(modf);
					printf("\t@SP,");
					preg(tree, r);
					printf("\n");
				}
			}
			if (table==cctab) {
				if (rlused) {
					modf = 'b';
					bregf = 1;
				}
				/*
				 * The flags of these are those of the value.  A
				 * multiplication or division leaves those of
				 * the 32 bit product, or lost them when the
				 * divisor was popped.
				 */
				if ((tree->t.op==ASPLUS || tree->t.op==ASMINUS
				 || tree->t.op==ASRSH || tree->t.op==ASLSH
				 || tree->t.op==ASAND || tree->t.op==ASOR
				 || tree->t.op==ASXOR)
				 && !ISLNG(tree->t.type) && !ISCHAR(tree->t.tr1->t.type))
					;
				else if ((tree->t.op==ASPLUS || tree->t.op==ASMINUS
				 || tree->t.op==ASRSH || tree->t.op==ASLSH)
				 && ISLNG(tree->t.type))
					;
				else {
					if (modf=='f') {
						printf("fcpzx\tf%d\n", r);
						nfloat++;
					} else {
						printf("test");
						if (modf)
							putchar(modf);
						putchar('\t');
						preg(tree, r);
						printf("\n");
					}
					zf4 = 1;
				}
				bregf = 0;
			}
			return(r);
		}
	}
	/*
	 * There's a last chance for this operator
	 */
	if (tree->t.op==LTOI) {
		r = rcexpr(tree->t.tr1, regtab, reg);
		if (r >= 0) {
			r++;
			goto fixup;
		}
	}
	r = tree->t.op;
	if (tree->t.type == STRUCT)
		error("Illegal operation on structure");
	else if (r > 0 && r < RFORCE && opntab[r])
		error("No code table for op: %s(%d) type: %d", opntab[r], r,
			tree->t.type);
	else
		error("No code table for op %d", r);
	return(reg);
}

/*
 * A library routine instead of an operator.  The name is the one of the
 * PDP-11 instruction table, with the underscore of C.
 */
union tree *
libop(t)
register union tree *t;
{
	register union tree *l;
	register op, type;

	op = t->t.op;
	type = t->t.type;
	l = t->t.tr1;
	switch (op) {

	case ULTOF:
		return(libcall("_ultof", type, l, TNULL));

	case UDIV:
		return(libcall("_udiv", type, l, t->t.tr2));

	case UMOD:
		return(libcall("_urem", type, l, t->t.tr2));

	case ULDIV:
		return(libcall("_uldiv", type, l, t->t.tr2));

	case ULMOD:
		return(libcall("_ulrem", type, l, t->t.tr2));

	/* hardlongs() has taken the address of the left operand already */
	case ULASDIV:
		return(libcall("_ualdiv", type, l, t->t.tr2));

	case ULASMOD:
		return(libcall("_ualrem", type, l, t->t.tr2));

	case LTIMES:
	case ULTIMES:
		return(libcall("_lmul", type, l, t->t.tr2));

	case LDIV:
		return(libcall("_ldiv", type, l, t->t.tr2));

	case LMOD:
		return(libcall("_lrem", type, l, t->t.tr2));

	case LASTIMES:
	case ULASTIMES:
		return(libcall("_almul", type, l, t->t.tr2));

	case LASDIV:
		return(libcall("_aldiv", type, l, t->t.tr2));

	case LASMOD:
		return(libcall("_alrem", type, l, t->t.tr2));
	}
	/* a register variable has no address */
	if (l->t.op==NAME && l->n.class==REG)
		return(tnode(ASSIGN, type, l, libcall(op==ASUDIV? "_udiv": "_urem",
		    type, ncopy(l), t->t.tr2)));
	return(libcall(op==ASUDIV? "_uadiv": "_uarem", type,
	    tnode(AMPER, l->t.type+PTR, l, TNULL), t->t.tr2));
}

/* call of a library routine with one or two arguments */
union tree *
libcall(name, type, a, b)
char *name;
union tree *a, *b;
{
	register union tree *f;

	f = getblk(sizeof(struct xtname));
	f->t.op = NAME;
	f->t.type = FUNC|type;
	f->n.class = EXTERN;
	f->n.regno = 0;
	f->n.offset = 0;
	f->x.name = (char *)getblk(strlen(name) + 1);
	strcpy(f->x.name, name);
	if (b)
		a = tnode(COMMA, INT, a, b);
	return(tnode(CALL, type, f, a));
}

/* a NAME node for a register */
union tree *
regnode(class, type, reg)
{
	register union tree *p;

	p = getblk(sizeof(struct tname));
	p->t.op = NAME;
	p->t.type = type;
	p->n.nloc = reg;
	p->n.class = class;
	p->n.offset = 0;
	p->n.regno = 0;
	return(p);
}

/* bit number of a single-bit constant, else -1 */
bitnum(v)
unsigned v;
{
	register n;

	if (v!=0 && (v&(v-1))==0) {
		for (n=0; (v >>= 1)!=0; n++)
			;
		return(n);
	}
	return(-1);
}

/*
 * Turn the AND/OR/ASAND/ASOR with a single-bit constant into the bit
 * reset/set operators, with the bit number as the constant.
 */
union tree *
bitop(tree, n)
register union tree *tree;
{

	if (ISCHAR(tree->t.tr1->t.type) && n>7)
		return(tree);
	tree->t.tr2->c.value = n;
	switch (tree->t.op) {
	case AND:
		tree->t.op = BITCLR;
		break;
	case ASAND:
		tree->t.op = ASBITCLR;
		break;
	case OR:
		tree->t.op = BITSET;
		break;
	case ASOR:
		tree->t.op = ASBITSET;
		break;
	}
	return(tree);
}

/*
 * A copy of an expression tree as getree() and extchar() build it: the code
 * generation works on the tree in place.
 */
union tree *
treecopy(p)
register union tree *p;
{
	register union tree *q;
	register i;
	int *from, *to;

	if (p==TNULL)
		return(TNULL);
	q = getblk(sizeof(union tree));
	from = (int *)p;
	to = (int *)q;
	for (i=0; i<sizeof(union tree)/sizeof(int); i++)
		to[i] = from[i];
	if ((opdope[p->t.op]&LEAF)==0 && p->t.op!=0) {
		q->t.tr1 = treecopy(p->t.tr1);
		if (opdope[p->t.op]&BINARY || p->t.op==FSEL)
			q->t.tr2 = treecopy(p->t.tr2);
	}
	return(q);
}

/* the registers are used up: try again the slow way (getree()) */
regover()
{
	if (regpanic)
		error("Register overflow: simplify expression");
	else
		longjmp(jmpbuf, 1);
}

/*
 * Try to compile the tree with the code table using
 * registers areg and up.  If successful,
 * return the register where the value actually ended up.
 * If unsuccessful, return -3.
 *
 * Most of the work is the macro-expansion of the
 * code table.
 */
cexpr(tree, table, areg)
register union tree *tree;
struct table *table;
{
	register union tree *p, *p1;
	register r, k;
	register struct table *ctable;
	int c;
	union tree *p2;
	char *string;
	int reg, reg1, rreg, flag, opd;
	struct optab *opt;

	zf9 = 1;
	lregf = 0;
	wregf = 0;
	p = tree;
	c = p->t.op;
	reg = areg;
	if (!(opdope[c]&LEAF))
		p1 = tree->t.tr2;
	opd = opdope[c];
	/*
	 * When the value of a relational or a logical expression is
	 * desired, more work must be done.
	 */
	if ((opd&RELAT||c==LOGAND||c==LOGOR||c==EXCLA) && table!=cctab) {
		cbranch(tree, c=isn++, 1, reg);
		rcexpr((union tree *)&czero, table, reg);
		branch(isn, 0, 0);
		label(c);
		rcexpr((union tree *)&cone, table, reg);
		label(isn++);
		return(reg);
	}
	if(c==QUEST) {
		if (table==cctab)
			return(-3);
		cbranch(tree->t.tr1, c=isn++, 0, reg);
		rreg = rcexpr(p1->t.tr1, table, reg);
		branch(r=isn++, 0, 0);
		label(c);
		reg = rcexpr(p1->t.tr2, table, rreg);
		if (rreg!=reg && p1->t.tr2->t.op!=CALL)
			movreg(reg, rreg, tree->t.tr2);
		label(r);
		return(rreg);
	}
	areg = reg;
	reg = oddreg(tree, reg);
	reg1 = reg+1;
	/*
	 * long values take 2 registers.
	 */
	if ((ISLNG(tree->t.type)||opd&RELAT&&ISLNG(tree->t.tr1->t.type))
	   && tree->t.op!=ITOL)
		reg1++;
	/*
	 * Leaves of the expression tree
	 */
	if ((r = chkleaf(tree, table, reg)) >= 0)
		return(r);
	/*
	 * x + (-n) is better done as x-n.
	 */
	if ((c==PLUS||c==ASPLUS) && p1->t.op==CON
	 && p1->c.value<= -1 && p1->c.value>= -16) {
		p1->c.value = -p1->c.value;
		c = ++tree->t.op;
	}
	if (table==cregtab)
		table = regtab;
	/*
	 * Account for longs and oddregs; below is really
	 * r = nreg - reg - (reg-areg) - (reg1-reg-1);
	 */
	r = nreg - reg + areg - reg1 + 1;
	/* efftab is tried first for the flags, but a product or quotient leaves wrong ones */
	if (table!=cctab || c==INCAFT || c==DECAFT || c==MOD || c==TIMES || c==DIVIDE
	 || ISLNG(tree->t.type) && (c==AND || c==OR || c==EXOR)
	 || c==ASSIGN || c==CALL || c==LOAD || c==CALL2
	 || (opt = match(tree, efftab, r, 0)) == 0)
		if ((opt=match(tree, table, r, 0))==0)
			return(-3);
	string = opt->tabstring;
	p1 = tree->t.tr1;
	if (p1->t.op==FCON && p1->f.value>0) {
		if (k = fpfind(p1))
			p1->f.value = k;
		else
			outfp(p1, 1);
	}
	p2 = 0;
	if (opdope[tree->t.op]&BINARY) {
		p2 = tree->t.tr2;
		if (p2->t.op==FCON && p2->f.value>0) {
			if (k = fpfind(p2))
				p2->f.value = k;
			else
				outfp(p2, 1);
		}
	}
loop:
	/*
	 * The 0200 bit asks for a tab.
	 */
	if ((c = *string++) & 0200) {
		c &= 0177;
		putchar('\t');
	}
	switch (c) {

	case '\n':
		bregf = 0;
		break;

	case '\0':
		if (!isfloat(tree))
			if (tree->t.op==MOD||tree->t.op==ASMOD) {
				reg--;
				if (ISLNG(tree->t.type))
					reg--;
			}
		return(reg);

	case '@':
		printf("@SP");
		goto loop;

	case '#':
		printf("#%%");
		goto loop;

	case '"':
		printf("@");
		goto loop;

	/* A1 */
	case 'A':
		p = p1;
	adr:
		c = 0;
		if (*string=='+') {
			c = 1;
			string++;
		}
		if (*string=='\'') {
			wregf = 1;
			string++;
		}
		if ((tree->t.op==INCAFT||tree->t.op==DECAFT) && p->t.op==STAR
		 && p->t.tr1->n.nloc<8)
			zf8 = 1;
		pname(p, c);
		wregf = 0;
		goto loop;

	/* A2 */
	case 'B':
		p = p2;
		goto adr;

	/* I */
	case 'M':
		if ((c = *string)=='\'')
			string++;
		else
			c = 0;
		prins(tree->t.op, tree->t.type==FLOAT || tree->t.type==DOUBLE, c, instab);
		goto loop;

	case 'T':
		if (!(opd&LEAF) && dcalc(p1, 0)<6) {
			putchar('k');
			goto loop;
		}

	/* B1 */
	case 'C':
		if ((opd&LEAF) != 0)
			p = tree;
		else
			p = p1;
		goto pbyte;

	case 'P':
		if (dcalc(p2, 0)<6) {
			putchar('k');
			goto loop;
		}

	/* B2 */
	case 'D':
		p = p2;
	pbyte:
		if (ISCHAR(p->t.type)) {
			putchar('b');
			bregf = 1;
		}
		if (regkind(p)) {
			if (p->t.type==DOUBLE)
				putchar('d');
			else if (p->t.type==FLOAT)
				putchar('s');
			else
				putchar('l');
		}
		goto loop;

	/* BE */
	case 'L':
		if ((opd&LEAF) != 0)
			p = tree;
		else
			p = p1;
		if (regkind(p)=='l')
			putchar('l');
		goto loop;

	case 'V':
		/* isfloat() looks at the operands of a relation, but its value is an int */
		if (isfloat(p) && (opdope[p->t.op]&RELAT)==0)
			putchar('f');
		goto loop;

	/* F */
	case 'G':
		p = p1;
		flag = 01;
		goto subtre;

	/* S */
	case 'K':
		p = p2;
		flag = 02;
		goto subtre;

	/* H */
	case 'H':
		p = tree;
		flag = 04;

	subtre:
		ctable = regtab;
		if (flag&04)
			ctable = cregtab;
		c = *string++ - 'A';
		r = 0;
		k = 0;
		if (*string=='!') {
			string++;
			r = 1;
			k = 1;
		}
		if ((c&02)!=0)
			ctable = sptab;
		if ((c&04)!=0)
			ctable = cctab;
		if ((flag&01) && ctable==regtab && (c&01)==0
		  && (tree->t.op==TIMES||tree->t.op==DIVIDE
		   || tree->t.op==ASTIMES||tree->t.op==ASDIV||tree->t.op==ITOL))
			ctable = cregtab;
		if (ISLNG(p->t.type) || opdope[p->t.op]&RELAT && ISLNG(p->t.tr1->t.type))
			if (p->t.op!=ITOL) {
				reg = (reg+1) & ~01;
				reg1 = reg+2;
			}
		if (c&010)
			r += reg1;
		else
			/* `F!' (k) wants the value in reg+1, the low word of the pair that is sign extended next */
			if (opdope[p->t.op]&LEAF || p->t.degree < 2 || k)
				r += reg;
			else
				r += areg;
		if (p->t.op==CALL) {
			if (tree->t.op==FTOL || tree->t.op==FTOI)
				zf1++;
			/* with `F!' (k) r is the odd register already */
			else if (tree->t.op==ITOF && !k)
				zf2++;
		}
		rreg = rcexpr(p, ctable, r);
		/* a function result must be moved to the register the operator wants, too (but see intmul()) */
		if ((p->t.op==CALL || p->t.op==CALL2) && !intmul(tree))
			goto loop;
		if (ctable!=regtab && ctable!=cregtab)
			goto loop;
		if (c&010) {
			if (rreg!=r)
				movreg(rreg, r, p);
		} else if (rreg!=reg) {
			if (k==0)
				movreg(rreg, reg, p);
			else if (rreg!=reg+1)
				movreg(rreg, reg+1, p);
		}
		goto loop;

	case 'U':
		lregf = 1;

	/* R */
	case 'I':
		r = reg;
		if (*string=='-') {
			string++;
			r--;
			if (regkind(tree)=='l')
				r--;
		}
		goto prg;

	case 'E':
		printf("r1");
		goto loop;

	case 'R':
		printf("f%d", reg);
		nfloat++;
		goto loop;

	case 'O':
		printf("rr0");
		goto loop;

	case 'Q':
		printf("rh0");
		goto loop;

	case 'F':
		printf("r0");
		goto loop;

	case 'S':
		printf("rh%d", zreg(reg));
		goto loop;

	case 'Y':
		if (reg>0)
			printf("rq4");
		else
			printf("rq0");
		goto loop;

	case 'N':
		r = 6;
		goto pregp;

	/* R1 */
	case 'J':
		r = reg1;
	prg:
		if (*string=='+') {
			string++;
			r++;
		}
		if (*string=='\'') {
			string++;
			wregf = 1;
		}
		if ((tree->t.type==FLOAT || tree->t.type==DOUBLE) && r>=7 || r>nreg)
			regover();
	pregp:
		preg(tree, r);
		goto loop;

	case 'W':
		printf("SP");
		goto loop;

	/*
	 * Mask used in field assignments
	 */
	case 'Z':
		printf("#%%%x", ~tree->F.mask);
		goto loop;

	/*
	 * Sign/zero extension for / % and PTOI
	 */
	case 'X':
		if (tree->t.op==TIMES || tree->t.op==ASTIMES)
			goto loop;
		if (ISLNG(tree->t.type)) {
			printf("extsl\trq%d\n", zreg(reg-2));
			goto loop;
		}
		/* as the PDP-11 table: an unsigned operand is zero extended */
		if (tree->t.type==UNSIGN
		 || tree->t.op!=PTOI && (uns(tree->t.tr1) || uns(tree->t.tr2))) {
			printf("xor\tr%d,r%d\n", zreg(reg-1), zreg(reg-1));
			goto loop;
		}
		printf("exts\trr%d\n", zreg(reg-1));
		goto loop;
	}
	putchar(c);
	goto loop;
}

/* non-zero for a conversion of *x where x is not in a register (see match()) */
memstar(p)
register union tree *p;
{
	if ((opdope[p->t.op]&CNVRT)==0 || p->t.tr1->t.op!=STAR)
		return(0);
	p = p->t.tr1->t.tr1;
	return((opdope[p->t.op]&LEAF)==0 || p->n.class!=REG);
}

/* non-zero for the integer multiply/divide operators (see oddreg()) */
intmul(t)
register union tree *t;
{
	switch (t->t.op) {
	case PTOI:
	case TIMES:
	case DIVIDE:
	case MOD:
	case ASTIMES:
	case ASDIV:
	case ASMOD:
		return(!isfloat(t));
	}
	return(0);
}

/*
 * Compile a function argument.
 * Return the number of bytes pushed,
 * for future popping.
 */
comarg(tree, flagp)
register union tree *tree;
int *flagp;
{
	register retval;
	register size;

	if (tree->t.op==STRASG) {
		size = tree->F.mask;
		tree = tree->t.tr1;
		tree = strfunc(tree);
		if (size <= sizeof(int)) {
			paint(tree, INT);
			goto normal;
		}
		if (size <= sizeof(long)) {
			paint(tree, LONG);
			goto normal;
		}
		if (tree->t.op!=NAME && tree->t.op!=STAR) {
			error("Unimplemented structure assignment");
			return(0);
		}
		tree = tnode(AMPER, STRUCT+PTR, tree, TNULL);
		tree = tnode(PLUS, STRUCT+PTR, tree, tconst(size, INT));
		tree = optim(tree);
		retval = rcexpr(tree, regtab, 0);
		size >>= 1;
		printf("ld\tr0,#%%%x\n", size);
		/*
		 * Both pointers go to the last word; lddr leaves SP one word
		 * below the copy.  (The MUTOS c1 decrements by 1 and leaves
		 * SP odd and too low: structure arguments arrive garbled.)
		 */
		printf("dec\tSP,#%%2\ndec\tr%d,#%%2\n", zreg(retval));
		printf("lddr\t@SP,@r%d,r0\n", zreg(retval));
		printf("inc\tSP,#%%2\n");
		return(size*2);
	}
normal:
	rcexpr(tree, sptab, 0);
	retval = arlength(tree->t.type);
	return(retval);
}

/*
 * Compile an initializing expression
 */
doinit(type, tree)
register type;
register union tree *tree;
{
	float sfval;
	double fval;
	long lval;
	int chrf;

	chrf = 0;
	if (ISCHAR(type)) {
		printf("BV");
		chrf = 1;
		if (tree->t.type&XTYPE)
			goto illinit;
		type = INT;
	}
	if (type&XTYPE)
		type = INT;
	switch (type) {
	case INT:
	case UNSIGN:
		if (tree->t.op==FTOI) {
			if (tree->t.tr1->t.op!=FCON)
				goto illinit;
			tree = tree->t.tr1;
			tree->c.value = tree->f.fvalue;
			tree->t.op = CON;
		} else if (tree->t.op==LTOI) {
			if (tree->t.tr1->t.op!=LCON)
				goto illinit;
			tree = tree->t.tr1;
			lval = tree->l.lvalue;
			tree->t.op = CON;
			tree->c.value = lval;
		}
		if (tree->t.op == CON) {
			if (chrf)
				printf(" %%%x\n", tree->c.value);
			else
				printf("WV %%%x\n", tree->c.value);
		} else if (tree->t.op==AMPER) {
			printf("WV ");
			pname(tree->t.tr1, 0);
			putchar('\n');
		} else
			goto illinit;
		return;

	case DOUBLE:
	case FLOAT:
		if (tree->t.op==ITOF) {
			if (tree->t.tr1->t.op!=CON)
				goto illinit;
			fval = tree->t.tr1->c.value;
		} else if (tree->t.op==FCON)
			fval = tree->f.fvalue;
		else if (tree->t.op==LTOF) {
			if (tree->t.tr1->t.op!=LCON)
				goto illinit;
			fval = tree->t.tr1->l.lvalue;
		} else if (tree->t.op==CON || tree->t.op==LCON)
			fval = 0;	/* c0 writes a zero as an integer */
		else
			goto illinit;
		if (type==FLOAT) {
			sfval = fval;
			printf("WV %%%x;WV %%%x\n",
				((int *)&sfval)[0], ((int *)&sfval)[1]);
		} else
			printf("WV %%%x;WV %%%x;WV %%%x;WV %%%x\n",
				((int *)&fval)[0], ((int *)&fval)[1],
				((int *)&fval)[2], ((int *)&fval)[3]);
		return;

	case UNLONG:
	case LONG:
		if (tree->t.op==FTOL) {
			tree = tree->t.tr1;
			if (tree->t.op!=FCON)
				goto illinit;
			lval = tree->f.fvalue;
		} else if (tree->t.op==ITOL) {
			if (tree->t.tr1->t.op != CON)
				goto illinit;
			if (uns(tree->t.tr1))
				lval = (unsigned)tree->t.tr1->c.value;
			else
				lval = tree->t.tr1->c.value;
		} else if (tree->t.op==LCON)
			lval = tree->l.lvalue;
		else
			goto illinit;
		printf("LV %%%lx\n", lval);
		return;
	}
illinit:
	error("Illegal initialization");
}

movreg(r0, r1, tree)
union tree *tree;
{
	register d, s;

	if (r1==r0)
		return;
	d = zreg(r1);
	s = zreg(r0);
	if (ISLNG(tree->t.type)) {
		if (r0>=nreg || r1>=nreg)
			regover();
		printf("ldl\trr%d,rr%d\n", d, s);
		return;
	}
	/* isfloat() looks at the operands of a relation, but its value is an int */
	if (!isfloat(tree) || opdope[tree->t.op]&RELAT)
		printf("ld\tr%d,r%d\n", d, s);
	else
		printf("fld\tf%d,f%d\n", r1, r0);
}

/*
 * Print the name of register reg for the type of tree: FP, r%d, rr%d
 * (long), f%d (float), rl%d (byte).  The flags force a name format.
 */
preg(tree, reg)
register union tree *tree;
{
	register n, c;

	rlused = 0;
	if (reg==14) {
		printf("FP");
		return;
	}
	n = zreg(reg);
	if (wregf) {
		printf("r%d", n);
		wregf = 0;
		return;
	}
	if (lregf) {
		printf("rr%d", n);
		lregf = 0;
		return;
	}
	if ((c = regkind(tree))=='l')
		printf("rr%d", n);
	else if (c=='f') {
		printf("f%d", reg);
		nfloat++;
	} else if (bregf) {
		if (n < 9) {
			printf("rl%d", n);
			rlused = 1;
		} else
			error("byte-operation on register greater 8");
	} else
		printf("r%d", n);
}

/*
 * Map a code generator register number to the Z8000 register number used
 * in the output: 0..5 -> 2..7, 6..7 -> 0..1, others unchanged.
 */
zreg(r)
register r;
{
	if (r < 6)
		return(r+2);
	if (r > 7)
		return(r);
	return(r-6);
}

/* the label of a floating constant of the same value written before, 0 if none */
fpfind(p)
register union tree *p;
{
	register i, *q, *v;

	v = (int *)&p->f.fvalue;
	for (i=0; i<nfpool; i++) {
		q = (int *)&fptab[i].fvalue;
		if (v[0]==q[0] && v[1]==q[1] && v[2]==q[2] && v[3]==q[3])
			return(fptab[i].value);
	}
	return(0);
}

/*
 * Output a floating constant: label and four words (in the data section if
 * neg), and remember it in fptab.  A negative label marks a constant that
 * has been written.
 */
outfp(p, neg)
register union tree *p;
{
	register int *v;

	v = (int *)&p->f.fvalue;
	if (neg)
		fphead();
	printf("L%d:\n", p->f.value);
	printf("WV %%%x;WV %%%x;WV %%%x;WV %%%x\n", v[0], v[1], v[2], v[3]);
	if (neg) {
		fptail();
		p->f.value = -p->f.value;
	}
	if (nfpool < NFPOOL) {
		fptab[nfpool].value = p->f.value;
		fptab[nfpool].fvalue = p->f.fvalue;
		nfpool++;
	}
}
