int ra();
rc(n)
{
	if (n <= 0)
		return(1);
	return(ra(n - 1) + 1);
}
