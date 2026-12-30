/* overlay 3 */
int ra(), b2();

c1(x)
{
	return(x * 7 + b2(x));
}

rc(n)
{
	if (n <= 0)
		return(0);
	return(ra(n - 1) + 3);
}
