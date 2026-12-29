dense(x) { switch (x) { case 0: return(10); case 1: return(11); case 2: return(12); case 3: return(13); case 4: return(14);
	case 5: return(15); case 7: return(17); case 8: return(18); default: return(-1); } }
sparse(x) { switch (x) { case -30000: return(1); case -5: return(2); case 0: return(3); case 100: return(4); case 1000: return(5);
	case 5000: return(6); case 12000: return(7); case 20000: return(8); case 32767: return(9); case 077: return(10);
	case 200: return(11); case 300: return(12); case 400: return(13); case 500: return(14); } return(0); }
small(c) char c; { switch (c) { case 'a': return(1); case -1: return(2); } return(3); }
uns(u) unsigned u; { switch (u) { case 0xffff: return(1); case 0x8000: return(2); case 1: return(3); } return(4); }
int xs[] = { -30000, -5, 0, 100, 1000, 5000, 12000, 20000, 32767, 63, 200, 300, 400, 500, 7 };
many(a,b,c,d,e,f,g,h,i,j) char c; long d; double e; unsigned char g; float h; long j;
{ printf("%d %d %d %ld %ld %d %d %ld %d %ld\n", a,b,c,d,(long)(e*2),f,g,(long)(h*2),i,j); return(a+j); }
fib(n) { return(n < 2 ? n : fib(n-1) + fib(n-2)); }
long fact(n) long n; { return(n <= 1L ? 1L : n * fact(n - 1)); }
add(a,b) { return(a+b); }
int g[10];
main()
{
	int i; register int r1, r2, r3, r4, r5, r6;
	int a, b, c, d, e, f;
	for (i = -1; i < 10; i++) printf("%d ", dense(i));
	printf("\n");
	for (i = 0; i < 15; i++) printf("%d ", sparse(xs[i]));
	printf("\n%d %d %d\n", small('a'), small(-1), small(0));
	printf("%d %d %d %d\n", uns(-1), uns(0x8000), uns(1), uns(2));
	printf("%d\n", many(1,2,-3,100000L,2.5,6,200,1.5,9,-100000L));
	printf("%d %ld\n", fib(15), fact(12L));
	printf("%d\n", add(add(add(1,2),add(3,4)),add(add(5,6),add(7,8))));
	a = 1; b = 2; c = 3; d = 4; e = 5; f = 6;
	printf("%d\n", ((a+b)*(c+d) - (e+f)*(a-d)) * ((b*c + d*e) - (f*a + b*d)) / ((a+f)*(b+e) - (c+d)));
	printf("%d\n", a + (b + (c + (d + (e + (f + (a * (b + (c * (d + (e * (f + 1))))))))))) );
	r1 = a; r2 = b; r3 = c; r4 = d; r5 = e; r6 = f;
	printf("%ld\n", r1*100000 + r2*10000 + r3*1000 + r4*100 + r5*10 + r6);
	for (i = 0; i < 10; i++) g[i] = i * i;
	for (r1 = 0, r2 = 0; r1 < 10; ++r1) r2 += g[r1] + add(g[r1], g[9-r1]);
	printf("%d\n", r2);
}
