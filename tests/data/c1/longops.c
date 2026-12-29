long a[4]; int k = 1, j = 2; char c[4]; int ia[4]; long *lp;
long id(x) long x; { return(x); }
two(x, y) long x, y; { printf("%ld %ld\n", x, y); }
main()
{
	long v[3], w[3], x;
	int m, n;
	char *cp; int *ip;
	a[1] = 100000L; c[2] = -3; ia[2] = 1000; cp = &c[2]; ip = &ia[2]; lp = &a[1];
	a[k] += *cp;  printf("%ld\n", a[k]);
	a[k] += c[j]; printf("%ld\n", a[k]);
	a[k] += *ip;  printf("%ld\n", a[k]);
	*lp += *cp;   printf("%ld\n", *lp);
	a[k] *= c[j]; printf("%ld\n", a[k]);
	a[k] /= ia[j]; printf("%ld\n", a[k]);
	a[k] %= c[j]; printf("%ld\n", a[k]);
	m = 1; n = 2; v[m] = -1L; w[n] = 127L;
	two((v[m] & w[n]) ? 1L : 0L, v[m] + w[n]);
	two(id((v[m] & w[n]) + 5L), id(w[n]) + (v[m] & w[n]));
	x = v[m] / w[n]; two(x, w[n] % (v[m] + 4L));
	two(w[n] * w[n], (v[m] | w[n]) - w[n] * (long)k);
}
