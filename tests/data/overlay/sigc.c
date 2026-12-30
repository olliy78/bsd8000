/* overlay 3 of sigm.c */
extern int inh[];
int ra(), b2(), a2(), jleave();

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

wwork(i)
{
	int (*f)();

	f = a2;
	return((*f)(i) + b2(i) + jsum(i));
}

jsum(i)
{
	return(i + a2(1));
}

/* the handler: calls into the other overlays, a longjmp inside itself */
hwork(n)
{
	int v;

	v = a2(3) + b2(n & 7) + ra(3);
	if (v != 12 + (n & 7) + 5 + 6)
		return(0);
	if (setjmp(inh) == 0) {
		jdeep(2);
		return(0);
	}
	return(a2(2) == 7 && b2(1) == 6);
}

jdeep(n)
{
	if (n == 0)
		jleave();
	return(b2(a2(n)) + jdeep(n - 1));
}
