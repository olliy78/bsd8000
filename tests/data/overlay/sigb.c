/* overlay 2 of sigm.c */
int a2(), rc();

b2(x)
{
	return(x + 5);
}

b1(x)
{
	return(a2(x) + b2(x));
}

rb(n)
{
	if (n <= 0)
		return(0);
	return(rc(n - 1) + 2);
}
