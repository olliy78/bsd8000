/*
 * probe KIND FUNCTION IN OUT: every record of IN is two longs a and b; OUT
 * gets for each {long result; long left; int bad;}.  KIND: 0 f(a, b) of two
 * longs, 1 f(&lv, b) with a long lv = a, 2 f(a, b) of two ints, 3 f(&iv, b)
 * with an int iv = a, 4 f(&cv, b) with a char cv = a, 5 ultof(a) (the result
 * is a double: its 8 bytes go to result and left).
 */
struct in { long a, b; };
struct out { int r[2]; long left; int bad; int pad; };
struct in ib[64];
struct out ob[64];
long lv;
int iv;
char cv;

long lmul(), ldiv(), lrem(), almul(), aldiv(), alrem(), uldiv(), ulrem(),
	ualdiv(), ualrem();
int udiv(), urem(), uadiv(), uarem(), sdivb(), sremb(), sshrb(), sudivb(),
	suremb(), sushrb(), udivb(), uremb(), ushrb();
double ultof();

struct fun { char *name; int (*f)(); } funs[] = {
	"lmul", (int (*)())lmul, "ldiv", (int (*)())ldiv,
	"lrem", (int (*)())lrem, "almul", (int (*)())almul,
	"aldiv", (int (*)())aldiv, "alrem", (int (*)())alrem,
	"uldiv", (int (*)())uldiv, "ulrem", (int (*)())ulrem,
	"ualdiv", (int (*)())ualdiv, "ualrem", (int (*)())ualrem,
	"udiv", udiv, "urem", urem, "uadiv", uadiv, "uarem", uarem,
	"sdivb", sdivb, "sremb", sremb, "sshrb", sshrb, "sudivb", sudivb,
	"suremb", suremb, "sushrb", sushrb, "udivb", udivb, "uremb", uremb,
	"ushrb", ushrb, "ultof", (int (*)())ultof, 0, 0
};

main(argc, argv)
	char **argv;
{
	int kind, in, out, n, i;
	register int (*f)();
	struct fun *p;
	int w[4];
	union { double d; long l[2]; } u;

	kind = atoi(argv[1]);
	for (p = funs; p->name; p++)
		if (strcmp(p->name, argv[2]) == 0)
			break;
	f = p->f;
	in = open(argv[3], 0);
	out = creat(argv[4], 0644);
	if (f == 0 || in < 0 || out < 0)
		exit(2);
	while ((n = read(in, (char *)ib, sizeof(ib))) > 0) {
		n /= sizeof(struct in);
		for (i = 0; i < n; i++) {
			long a, b;

			a = ib[i].a;
			b = ib[i].b;
			w[0] = w[1] = w[2] = w[3] = 0;
			lv = 0;
			switch (kind) {
			case 0:
				w[0] = a >> 16; w[1] = a; w[2] = b >> 16; w[3] = b;
				break;
			case 1:
				lv = a;
				w[0] = (int)&lv; w[1] = b >> 16; w[2] = b;
				break;
			case 2:
				w[0] = a; w[1] = b;
				break;
			case 3:
				iv = a;
				w[0] = (int)&iv; w[1] = b;
				break;
			case 4:
				cv = a;
				w[0] = (int)&cv; w[1] = b;
				break;
			case 5:
				w[0] = a >> 16; w[1] = a;
				break;
			}
			probe(f, w[0], w[1], w[2], w[3], &ob[i]);
			if (kind == 1)
				ob[i].left = lv;
			else if (kind == 3)
				ob[i].left = (long)(unsigned)iv;
			else if (kind == 4)
				ob[i].left = (long)(cv & 0377);
			else
				ob[i].left = 0;
			if (kind == 5) {
				u.d = ultof(a);
				*(long *)ob[i].r = u.l[0];
				ob[i].left = u.l[1];
			}
		}
		write(out, (char *)ob, n * sizeof(struct out));
	}
	exit(0);
}
