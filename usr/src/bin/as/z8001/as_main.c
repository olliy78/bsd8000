/*
 * as for the Z8001 -- main program, the source files, the output file and
 * the errors.  Options and messages are those of the PDP-11 as of 2.11BSD:
 *
 *	as [-] [-u] [-V] [-o objfile] [file ...]
 *
 * "--" (or no file) reads the standard input.  The files are assembled as
 * their concatenation.  Exit status 0, or 2 after an error.
 */
#include "as.h"

#define	OBUF	256
struct stream { long st_pos; int st_n; char st_buf[OBUF]; };
static struct stream streams[NSTREAM];

static char	*files[NFILE];		/* source files, in order */
static int	nfiles, ifile;
static int	lastc = '\n';		/* last character read from the files */
static char	stdname[] = "/tmp/atmXXXXXX";
static int	havestdin;
static char	modname[NAMELEN + 1];

static char	dashdash[] = "--";
static char	defout[] = "a.out";

/* setcon: the cell A becomes a constant; in pass 1 the high word of its value is B */
setcon(a, b)
register int *a;
register int b;
{
	if (pass == 0)
		a[1] = b;
	*a = 296;
	return (0);
}

/* symdef: definition of the cell A (size B) by the directive class g8d06 */
symdef(a, b)
register int *a;
register int b;
{
	register int t;

	if (pass == 0) {
		a[2] = b;
		switch (t = g8d06) {
		case 5:
			*a = 299;
			break;
		case 32:
			*a |= 32;
			break;
		case 6:
			*a |= 32;
		case 7:
			*a |= g90d0;
			a[1] = g9046;
			g9046 += b;
			break;
		default:
			error('x', "error in typdf");
		}
	}
	return ((int)a);
}

/* passini: start of a module with the symbol P of its name */
passini(p)
int *p;
{
	long a, b, c, d;
	register int i;
	register char *r;
	register char *q;

	g90c6 = 0;
	symend = symlim = symtop;
	iniobj();
	if (pass == 0) {
		gca06 = cpool0;
		curname = r = modname;
		q = ((struct sym *)p)->s_name;
		for (i = 0; i < NAMELEN && (*r = *q++); i++)
			r++;
		*r = 0;
		*p = 64;
	} else {
		for (i = 1; i < 8; i++) {
			sectab[i].se_pc++;
			sectab[i].se_pc &= ~1;
		}
		for (i = 3; i < 8; i++)
			sectab[i].se_d = sectab[i - 1].se_pc + sectab[i - 1].se_d;
		a = 16;
		b = sectab[2].se_pc;
		c = sectab[3].se_pc;
		d = sectab[4].se_pc;
		streams[ST_TEXT].st_pos = a;
		streams[ST_DATA].st_pos = a + b;
		streams[ST_TREL].st_pos = a + b + c;
		streams[ST_DREL].st_pos = a + (b << 1) + c;
		streams[ST_SYM].st_pos = a + ((b + c) << 1);
		/* the name of the module, looked up before this, is no symbol */
		streams[ST_SYM].st_n = 0;
		strxlen = 0;
		outhead = outtail = 0;
		gca70 = 0xe807;
		gca72 = b;
		gca74 = c;
		gca76 = d;
		gca78 = 0;
	}
	g90e2 = (int *)objtab;
	g9046 = 0;
	for (i = 1; i <= 4; i++)
		sectab[i].se_pc = 0;
	gca80 = 1;
	g90d0 = 3;
}

/* modend: end of a module (END) */
modend()
{
	secsave();
}

/* owrite: N bytes at P to the stream S; only in pass 2 */
owrite(s, p, n)
int s;
register char *p;
int n;
{
	register struct stream *sp;

	if (pass == 0)
		return;
	sp = &streams[s];
	while (n-- > 0) {
		sp->st_buf[sp->st_n++] = *p++;
		if (sp->st_n == OBUF)
			oflush(s);
	}
}

/* oflush: write the collected bytes of the stream S at their place */
oflush(s)
int s;
{
	register struct stream *sp;

	sp = &streams[s];
	if (sp->st_n > 0) {
		lseek(fd_out, sp->st_pos, 0);
		if (write(fd_out, sp->st_buf, sp->st_n) != sp->st_n)
			die("write error");
		sp->st_pos += sp->st_n;
		sp->st_n = 0;
	}
}

/* die: an error that ends the assembly; the object file is left empty */
die(s)
char *s;
{
	printf("as: %s\n", s);
	if (fd_out >= 0)
		creat(oname, 0666);
	quit(2);
}

quit(status)
int status;
{
	if (havestdin)
		unlink(stdname);
	exit(status);
}

/*
 * error: count it and print the file name and, as the as of the PDP-11 does,
 * a letter and the line number; the text behind them says more.
 */
error(c, s)
int c;
char *s;
{
	report(c, yylineno, s);
}

static
report(c, line, s)
int c, line;
char *s;
{
	errcount++;
	outmod = 0666;
	printf("%s\n%c %04d\t%s\n", curfile, c, line, s);
	fflush(stdout);
}

defla()
{
	error('x', "defla not implemented");
}

/* yyerror of the generated parser */
yyerror(s)
char *s;
{
	/* the parser stops in front of the newline of the line it cannot take */
	report('x', yylineno + (yytchar != '\n'), s);
}

/* valobj: restore the parser state; a new cell with the word at +4 of A as value */
valobj(a)
register unsigned *a;
{
	register struct obj *r12;

	stpop();
	r12 = getobj();
	r12->o_val = a[2];
	return ((int)r12);
}

/*
 * exprdo: the operation OP on the value cells A and B (B == 0: unary); A is the
 * result, B is marked free.  o_val = value, o_ref = relocation (0: absolute).
 */
struct obj *exprdo(a, op, b)
register struct obj *a;
register int op;
register struct obj *b;
{
	register int *r1, *r2;

	if (b == 0) {
		if (op != '+' && a->o_ref)
			error('e', "illegal expression");
		switch (op) {
		case '+':
			return (a);
		case '-':
			a->o_val *= -1;
			return (a);
		case 0x124:
			a->o_val = ~a->o_val;
			return (a);
		}
	} else {
		if (op != '-' && op != '+' && a->o_ref)
			error('e', "illegal expression");
		if ((op == '/' || op == 0x121) && b->o_val == 0) {
			error('e', "division by zero");
			b->o_val = 1;
		}
		switch (op) {
		case '<':
			a->o_val = a->o_val < b->o_val;
			goto out;
		case 0x3D3C:
			a->o_val = a->o_val <= b->o_val;
			goto out;
		case '>':
			a->o_val = a->o_val > b->o_val;
			goto out;
		case 0x3D3E:
			a->o_val = a->o_val >= b->o_val;
			goto out;
		case '=':
			a->o_val = a->o_val == b->o_val;
			goto out;
		case '+':
			if (a->o_ref && b->o_ref)
				error('e', "illegal expression");
			a->o_val += b->o_val;
			if (a->o_ref == 0)
				a->o_ref = b->o_ref;
			goto out;
		case '-':
			a->o_val -= b->o_val;
			if (a->o_ref && b->o_ref) {
				r1 = (int *)a->o_ref;
				r2 = (int *)b->o_ref;
				if (*r1 != *r2)
					error('e', "illegal expr");
				else
					a->o_ref = 0;
			}
			goto out;
		case 0x11E:
			a->o_val = a->o_val | b->o_val;
			goto out;
		case 0x11F:
			a->o_val = a->o_val & ~b->o_val;
			goto out;
		case '*':
			a->o_val = a->o_val * b->o_val;
			goto out;
		case '/':
			a->o_val = a->o_val / b->o_val;
			goto out;
		case 0x121:
			a->o_val = a->o_val % b->o_val;
			goto out;
		case 0x123:
			a->o_val = a->o_val >> (int)b->o_val;
			goto out;
		case 0x122:
			a->o_val = a->o_val << (int)b->o_val;
			goto out;
		case 0x120:
			a->o_val = a->o_val & b->o_val;
			goto out;
		}
	}
	error('e', "unimplemented operation in exprdo");
out:
	b->o_t = -1;
	return (a);
}

/* ---- the source files */

/* open file number I for reading */
static
openfile(i)
int i;
{
	register char *name;

	ifile = i;
	curfile = files[i];
	name = curfile == dashdash? stdname: curfile;
	if (yyin != stdin)
		fclose(yyin);
	if ((yyin = fopen(name, "r")) == 0) {
		printf("%s?\n", curfile);
		quit(2);
	}
	yylineno = 0;
}

/* the next character of the files, EOF after the last one; a file without a newline at its end gets one */
nextc()
{
	register int c;

	while ((c = getc(yyin)) == EOF) {
		if (lastc != '\n') {
			c = '\n';
			break;
		}
		if (ifile + 1 >= nfiles)
			return (EOF);
		openfile(ifile + 1);
	}
	return (lastc = c);
}

/* copy the standard input to a file, so that both passes can read it */
static
copystdin()
{
	register int n, f;
	char buf[512];

	if (havestdin)
		return;
	mktemp(stdname);
	if ((f = creat(stdname, 0600)) < 0) {
		printf("as: can't create tmpfile\n");
		exit(2);
	}
	havestdin++;
	while ((n = read(0, buf, sizeof buf)) > 0)
		if (write(f, buf, n) != n)
			die("write error");
	close(f);
}

static
addfile(name)
char *name;
{
	if (nfiles >= NFILE)
		die("too many files");
	files[nfiles++] = name;
}

/* the arguments, as the as of the PDP-11 reads them */
args(argc, argv)
int argc;
char **argv;
{
	register char *p;
	register int i;

	oname = defout;
	for (argc--, argv++; argc > 0 && **argv == '-'; argc--, argv++) {
		p = *argv + 1;
		if (p[0] == '-' && p[1] == 0)
			break;
		if (p[0] == 0 || p[0] == 'u')
			uflag++;
		else if (p[0] == 'V')
			;		/* overlays need nothing special here (M1.3) */
		else if (p[0] == 'o' && argc > 1) {
			oname = *++argv;
			argc--;
		} else
			break;
	}
	for (; argc > 0; argc--, argv++) {
		p = *argv;
		if (p[0] == '-' && p[1] == '-' && p[2] == 0) {
			if (!havestdin) {
				copystdin();
				addfile(dashdash);
			}
		} else
			addfile(p);
	}
	if (nfiles == 0) {
		copystdin();
		addfile(dashdash);
	}
	/* all must be there before anything is written */
	for (i = 0; i < nfiles; i++)
		openfile(i);
}

/* ---- the end of pass 2 */

static
finish()
{
	register struct sym *sp;
	register char *p;
	long size;
	int i, mask;
	char c;

	/* sizes of text and data and the number of symbols are unsigned 16-bit words */
	size = 16 + (((long)(unsigned)gca72 + (long)(unsigned)gca74) << 1) + ((long)(unsigned)gca78 << 3);
	for (i = 0; i < NSTREAM; i++)
		oflush(i);
	streams[ST_STR].st_pos = size;
	size = strxlen + 4;
	owrite(ST_STR, &size, 4);
	for (sp = outhead; sp; sp = sp->s_next) {
		if (sp->s_name[0] == 0)
			continue;
		for (p = sp->s_name; c = *p++ & 0177;)
			owrite(ST_STR, &c, 1);
		owrite(ST_STR, &c, 1);
	}
	oflush(ST_STR);
	gca78 <<= 3;
	lseek(fd_out, 0L, 0);
	if (write(fd_out, objhdr, 16) != 16)
		die("write error");
	mask = umask(0);
	umask(mask);
	chmod(oname, outmod & ~mask);
}

main(argc, argv)
int argc;
char **argv;
{
	register struct sym *sp;
	register int i;

	bufp2 = (char *)areas;
	bufp3 = area3;
	bufp4 = area4;
	sectab[2].se_a = ST_TEXT;
	sectab[2].se_b = ST_TREL;
	sectab[3].se_a = ST_DATA;
	sectab[3].se_b = ST_DREL;
	outmod = 0777;
	symcur = (char *)symarea;
	symend = symlim = symtop;
	hashini();
	clsini();
	args(argc, argv);

	/* pass 1 */
	for (i = 0; i < 8; i++)
		numcls[i] = '0';
	openfile(0);
	lastc = '\n';
	yysptr = yysbuf;
	yytchar = 0;
	yyparse();
	if (errcount) {
		creat(oname, 0666);
		quit(2);
	}

	/* pass 2 */
	pass = 1;
	for (sp = (struct sym *)symarea; (char *)sp < symcur; sp = symnext(sp))
		if (sp->s_t == 0x128)
			sp->s_t = 0x102;
	for (i = 0; i < 8; i++)
		numcls[i] = '0';
	openfile(0);
	lastc = '\n';
	yysptr = yysbuf;
	yytchar = 0;
	if ((fd_out = creat(oname, 0666)) < 0) {
		printf("%s?\n", oname);
		quit(2);
	}
	yyparse();
	finish();
	quit(errcount? 2: 0);
}
