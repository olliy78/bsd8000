struct s { char c; int i; long l; char n[5]; } a, b, arr[4];
struct s gs = { 'x', -2, 100000L, "abc" };
struct bf { unsigned a:3; unsigned b:5; unsigned c:8; int d:1; int e:7; } f;
int ia[] = { 1, -1, 32767, 0100000 };
long la[] = { 1L, -1L, 100000L, 2147483647L };
char ca[] = { 'a', -1, 127, 0200 };
unsigned char ua[] = { 0, 255, 128 };
char *sp[] = { "one", "two", 0 };
int *ip = &ia[2];
char str[] = "hello";
double da[] = { 1.5, -2.5, 100000.0, 0.1 };
float fa = 3.25;
unsigned long ul = 4000000000L;
struct s *pp = &gs;
int fn();
int (*fp)() = fn;
struct s mk(k) { struct s r; r = gs; r.i = k; return(r); }
fn(x) { return(x * 3); }
take(x, y, z) struct s x, z; { x.i += y; return(x.i + z.i); }
main()
{
	register int i; register char *p; register struct s *q;
	a = gs; b = a; b.i = 7;
	printf("%d %d %ld %s %d\n", a.c, a.i, a.l, a.n, b.i);
	for (i = 0; i < 4; i++) { arr[i] = gs; arr[i].i = i; arr[i].c = 'a' + i; }
	for (q = arr; q < &arr[4]; q++) printf("%c%d ", q->c, q->i);
	printf("\n");
	b = mk(42); printf("%d %ld %s\n", b.i, b.l, b.n);
	printf("%d %d\n", take(a, 5, b), a.i);
	printf("%d\n", mk(9).i);
	f.a = 5; f.b = 17; f.c = 200; printf("%d %d %d %d %d\n", f.a, f.b, f.c, f.d, f.e);
	f.a = 9; f.b += 20; f.c--; f.d = 1; f.e = -3;
	printf("%d %d %d %d %d\n", f.a, f.b, f.c, f.d != 0, f.e);
	printf("%d %d %d %d\n", ia[0], ia[1], ia[2], ia[3]);
	printf("%ld %ld %ld %ld\n", la[0], la[1], la[2], la[3]);
	printf("%d %d %d %d %d %d %d\n", ca[0], ca[1], ca[2], ca[3], ua[0], ua[1], ua[2]);
	for (i = 0; sp[i]; i++) printf("%s ", sp[i]);
	printf("%d %s %d\n", *ip, str, sizeof str);
	printf("%ld %ld %ld %ld %ld %ld\n", (long)(da[0]*4), (long)(da[1]*4), (long)da[2], (long)(da[3]*1000000.), (long)(fa*4), (long)(ul / 1000));
	printf("%s %d %d\n", pp->n, (*fp)(14), fp(-1));
	for (p = str; *p; p++) if (*p == 'l') *p = 'L';
	printf("%s\n", str);
}
