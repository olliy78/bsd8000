struct p { int x, y; } pt;
struct q { int a, b, c; };
struct q gq = { 1, 2, 3 };
struct p mkp(a) { struct p r; r.x = a; r.y = a * 2; return(r); }
struct q mkq(a) { struct q r; r.a = a; r.b = a+1; r.c = a+2; return(r); }
s2(p) struct p p; { return(p.x * 100 + p.y); }
s3(u, p, v) struct q p; { return(u*10000 + p.a * 100 + p.b * 10 + p.c + v); }
pass(p) struct q *p; { return(s3(7, *p, 1)); }
double half(x) double x; { return(x / 2); }
float fl(x) float x; { return(x + 1); }
long lm(a, b) long a, b; { return(a * b); }
char ch(x) { return(x); }
int fac(n) { return(n ? n * fac(n-1) : 1); }
int (*tab[])() = { fac, ch };
main()
{
	register struct q *r;
	struct q q, qa[3];
	int i; double d; float f;
	pt = mkp(21); printf("%d %d %d\n", pt.x, pt.y, s2(pt));
	printf("%d\n", s2(mkp(3)));
	q = mkq(4); printf("%d %d %d\n", q.a, q.b, q.c);
	printf("%d %d %d\n", s3(1, q, 2), s3(2, gq, 0), s3(3, mkq(1), 0));
	r = &q; i = 1; qa[i] = *r; qa[i+1] = qa[i]; printf("%d %d\n", pass(&qa[2]), qa[1].c);
	d = half(5.0); f = fl(2.5); printf("%d %d %d\n", (int)(d*4), (int)(f*4), (int)(half(fl(1.0))*8));
	printf("%ld %d %d %d\n", lm(1000L, -2000L), ch(511), (*tab[0])(5), (*tab[i])(321));
	d = 0; for (i = 1; i <= 10; i++) d += 1.0 / i; printf("%d\n", (int)(d * 1000));
	f = 1.5; f *= 3; f++; --f; printf("%d %d %d\n", (int)(f*10), f > 4.4, f == 4.5);
	d = -d; printf("%d %d %d\n", (int)(d*100), d < 0, !d);
	{ long l; unsigned u; l = d * 100000.0; u = 40000.0; d = u; printf("%ld %u %d\n", l, u, (int)(d/100)); }
	asm("ld r2,#77"); printf("%d\n", 1);
}
