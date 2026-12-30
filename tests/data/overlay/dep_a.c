int rb();
ra(n)
{
	if (n <= 0)
		return(1);
	return(rb(n - 1) + 1);
}
