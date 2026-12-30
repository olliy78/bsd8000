/* overlay 1 of sigm.c */
int b2(), c1(), rb(), jleave();
extern int inh[];

static sq(x)
{
	return(x * x);
}

a1(x)
{
	int (*f)();

	f = sq;
	return(sq(x) + b2(x) + (*f)(2));
}

a2(x)
{
	return(sq(x) + 3);
}

ra(n)
{
	if (n <= 0)
		return(0);
	return(rb(n - 1) + 1);
}
