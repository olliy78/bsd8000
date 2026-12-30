/* overlay 1 */
int b2(), c1(), rb(), slidea();

static sq(x)
{
	return(x * x);
}

int (*getsq())()
{
	return(sq);
}

a2(x)
{
	return(sq(x) + 3);
}

int (*geta2())()
{
	return(a2);
}

a1(x)
{
	int (*f)();

	f = sq;
	return(a2(x) + b2(x + 1) + (*f)(2) + c1(1));
}

long al(x, n)
	long x;
{
	long bl();

	return(x * n + bl(x, n));
}

ra(n)
{
	if (n <= 0)
		return(0);
	return(rb(n - 1) + 1);
}
