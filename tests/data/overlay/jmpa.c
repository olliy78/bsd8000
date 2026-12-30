/* overlay 1 */
extern int env[], inner[];
int jb(), jc(), bounce();

ja(n)
{
	if (n < 0)
		return(11);
	return(jb(n + 1) + 1);
}

/* setjmp in an overlay, longjmp from deeper overlays and from the base */
jlocal(n)
{
	register int k;
	int v;

	k = 7;
	v = setjmp(inner);
	if (v == 0) {
		if (n & 1)
			jb(-n - 1);
		else
			bounce(n);
		return(-1);
	}
	if (jc(0) != 3)
		return(-2);
	return(n + k);
}
