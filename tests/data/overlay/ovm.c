/*
 * Base of the test program with overlays: calls between the base and three
 * overlays (ova.c, ovb.c, ovc.c), function pointers, long results, register
 * variables across thunks, recursion through the overlays.  The same objects
 * linked without overlays print the same.
 */
int a1(), a2(), b1(), b2(), c1(), ra(), rb(), rc(), slidea(), slideb(), slidec();
long al(), bl();
int (*getsq())(), (*geta2())(), (*getb2())();
int (*tab[])() = { a1, b1, c1, a2, b2 };

apply(f, x)
	int (*f)();
{
	return((*f)(x));
}

basef(x)
{
	return(x * 2 + 1);
}

regs()
{
	register int r, s, t, u, v, w;
	int i, sum;

	r = 1; s = 2; t = 3; u = 4; v = 5; w = 6;
	sum = 0;
	for (i = 0; i < 50; i++) {
		sum += a1(i) + b1(i) + c1(i) + slidea(i) + slideb(i) + slidec(i);
		r += s; s += t; t += u; u += v; v += w; w += 1;
	}
	printf("regs %d %d %d %d %d %d %d\n", r, s, t, u, v, w, sum);
}

main()
{
	int i, (*f)();
	long x;

	printf("direct %d %d %d\n", a1(5), b1(6), c1(7));
	for (i = 0; i < 5; i++)
		printf("tab %d %d\n", (*tab[i])(i + 3), apply(tab[i], i + 8));
	regs();
	x = al(100000L, 7) + bl(-5L, 3);
	printf("long %ld\n", x);
	printf("same %d %d %d\n", geta2() == tab[3], geta2() == a2,
		getb2() == tab[4]);
	f = getsq();
	printf("static %d %d\n", (*f)(12), apply(f, 13));
	printf("base %d\n", apply(basef, 4));
	printf("rec %d %d %d\n", ra(100), rb(50), rc(7));
	printf("done\n");
	exit(0);
}
