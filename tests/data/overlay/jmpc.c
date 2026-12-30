/* overlay 3 */
extern int env[], inner[];
int ja();

jc(n)
{
	if (n == 0)
		return(3);
	longjmp(env, n);
	return(-1);
}

jfar(n)
{
	longjmp(inner, n + 1);
	return(-1);
}
