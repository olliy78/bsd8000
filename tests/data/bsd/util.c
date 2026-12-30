/*
 * Print functions of the BSD test programs.  Every check is one line "name value"; a call that failed is printed as
 * "name E<errno>".
 */
int errno;
int regs[32], regsp, regsq;		/* regchk() of the stubs */

len(s)
register char *s;
{
	register int n;

	for (n = 0; s[n]; n++)
		;
	return (n);
}

out(s)
char *s;
{
	write(1, s, len(s));
}

outn(v)
long v;
{
	char b[16];
	register int i;
	int neg;

	neg = v < 0;
	if (neg)
		v = -v;
	i = sizeof b;
	b[--i] = 0;
	do {
		b[--i] = '0' + (int)(v % 10);
		v /= 10;
	} while (v);
	if (neg)
		b[--i] = '-';
	out(&b[i]);
}

/* a plain value */
p(name, v)
char *name;
long v;
{
	out(name);
	out(" ");
	outn(v);
	out("\n");
}

/* the result of a system call */
r(name, v)
char *name;
long v;
{
	if (v == -1L) {
		out(name);
		out(" E");
		outn((long)errno);
		out("\n");
	} else
		p(name, v);
}

/* the result of a call that returns int */
c(name, v)
char *name;
int v;
{
	r(name, (long)v);
}

s(name, v)
char *name, *v;
{
	out(name);
	out(" ");
	out(v);
	out("\n");
}

same(a, b)
register char *a, *b;
{
	while (*a && *a == *b)
		a++, b++;
	return (*a == *b);
}

wait(sp)
int *sp;
{
	return (wait4(-1, sp, 0, (char *)0));
}

exit(n)
int n;
{
	_exit(n);
}

/* sigvec without flags: interrupted calls are not restarted */
signal_(sig, fn)
int sig;
int (*fn)();
{
	int v[4];	/* struct sigaction: handler, mask, flags */

	v[0] = (int)fn;
	v[1] = v[2] = v[3] = 0;
	return (sigaction(sig, v, (int *)0));
}
