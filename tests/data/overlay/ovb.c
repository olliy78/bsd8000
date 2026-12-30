/* overlay 2 */
int a2(), rc(), basef();

b2(x)
{
	return(x + basef(x));
}

int (*getb2())()
{
	return(b2);
}

b1(x)
{
	return(a2(x) + b2(x));
}

long bl(x, n)
	long x;
{
	return(x / n + x % n);
}

rb(n)
{
	if (n <= 0)
		return(0);
	return(rc(n - 1) + 2);
}
