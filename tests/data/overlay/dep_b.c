int rc();
rb(n)
{
	if (n <= 0)
		return(1);
	return(rc(n - 1) + 1);
}
