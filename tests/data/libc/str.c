/*
 * String, memory, conversion, sorting and ctype functions, on random input made by a generator of our own.  The host
 * compiles the same file: both must print the same.  Every value printed fits into 16 bits or is printed with %ld.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <ctype.h>

long	seed;

int
rnd(n)
int n;
{
	seed = (seed * 1103515245L + 12345L) & 0x7fffffffL;
	return ((int)((seed >> 16) % n));
}

/* a random string of at most `max' characters out of `set' */
void
word(s, max, set)
char *s, *set;
int max;
{
	int i, len, k;

	k = strlen(set);
	len = rnd(max + 1);
	for (i = 0; i < len; i++)
		s[i] = set[rnd(k)];
	s[len] = 0;
}

void
show(tag, s, n)
char *tag, *s;
int n;
{
	int i;

	printf("%s", tag);
	for (i = 0; i < n; i++)
		printf(" %d", s[i] & 0377);
	printf("\n");
}

long
pos(p, base)
char *p, *base;
{
	return (p ? (long)(p - base) : -1L);
}

int
sign(v)
int v;
{
	return (v < 0 ? -1 : v > 0);
}

int
cmpi(a, b)
const void *a, *b;
{
	long x, y;

	x = *(long *)a;
	y = *(long *)b;
	return (x < y ? -1 : x > y);
}

int
cmps(a, b)
const void *a, *b;
{
	return (strcmp(*(char **)a, *(char **)b));
}

void
strings()
{
	char a[64], b[64], c[128], d[128], set[8];
	int i, n, m, ch;
	char *p, *q, *save;

	word(a, 30, "abcAB \t.");
	word(b, rnd(2) ? 3 : 30, "abcAB \t.");
	n = rnd(40);
	ch = "abcAB \t.z"[rnd(9)];
	printf("len %ld cmp %d ncmp %d case %d ncase %d\n", (long)strlen(a), sign(strcmp(a, b)), sign(strncmp(a, b, n)),
	    sign(strcasecmp(a, b)), sign(strncasecmp(a, b, n)));
	printf("chr %ld rchr %ld idx %ld ridx %ld nul %ld\n", pos(strchr(a, ch), a), pos(strrchr(a, ch), a),
	    pos(index(a, ch), a), pos(rindex(a, ch), a), pos(strchr(a, 0), a));
	printf("str %ld pbrk %ld spn %ld cspn %ld\n", pos(strstr(a, b), a), pos(strpbrk(a, b), a), (long)strspn(a, b),
	    (long)strcspn(a, b));
	memset(c, '#', sizeof c);
	strcpy(c, a);
	strcat(c, b);
	show("cpycat", c, 66);
	memset(c, '#', sizeof c);
	strcpy(c, a);
	strncat(c, b, n);
	show("ncat", c, 66);
	memset(c, '#', sizeof c);
	strncpy(c, a, n);
	show("ncpy", c, 48);
	strcpy(c, a);
	p = strdup(a);
	printf("dup %d\n", strcmp(p, a));
	free(p);
	word(set, 3, "bB. ");
	strcpy(c, a);
	printf("tok");
	for (p = strtok(c, set); p; p = strtok((char *)0, set))
		printf(" [%s]", p);
	printf("\n");
	strcpy(c, a);
	save = c;
	printf("sep");
	while ((q = strsep(&save, set)) != 0)
		printf(" [%s]", q);
	printf("\n");
}

void
memory()
{
	unsigned char m[128], w[128];
	int i, from, to, len, ch;

	for (i = 0; i < 100; i++)
		m[i] = rnd(256);
	from = rnd(30);
	to = rnd(30);
	len = rnd(60);
	for (i = 0; i < 100; i++)
		w[i] = m[i];
	bcopy((char *)w + from, (char *)w + to, len);
	show("bcopy", (char *)w, 100);
	for (i = 0; i < 100; i++)
		w[i] = m[i];
	memcpy((char *)w + 100 - 28, (char *)m + from, rnd(28));
	show("memcpy", (char *)w, 100);
	ch = rnd(256);
	printf("memchr %ld bcmp %d memcmp %d %d\n", pos((char *)memchr((char *)m, ch, 100), (char *)m),
	    bcmp((char *)m + from, (char *)m + to, len) != 0, sign(memcmp((char *)m + from, (char *)m + to, len)),
	    sign(memcmp((char *)m, (char *)m, len)));
	for (i = 0; i < 100; i++)
		w[i] = m[i];
	printf("memccpy %ld\n", pos((char *)memccpy((char *)w, (char *)m + from, ch, len), (char *)w));
	show("memccpy", (char *)w, 100);
	memset((char *)w + from, ch, len);
	show("memset", (char *)w, 100);
	bzero((char *)w + to, len);
	show("bzero", (char *)w, 100);
}

void
numbers()
{
	static char *digits[] = { "", "0", "12", "-12", "+7", "  42xyz", "\t\n-32768", "32767", "65535", "0x1f", "017", "08",
	    "1234567890", "-2147483647", "2147483647", "4294967295", "99999999999", "-99999999999", "z", "1z", "0b1" };
	int i, base;
	char *end, b[20];
	long v;

	for (i = 0; i < sizeof digits / sizeof digits[0]; i++) {
		for (base = 0; base <= 36; base += base < 2 ? 2 : base < 10 ? 8 : base < 16 ? 6 : 20) {
			v = strtol(digits[i], &end, base);
			/* the host has a long of 64 bits: show only what fits into 32 */
			if (v > 2147483647L)
				v = 2147483647L;
			if (v < -2147483647L - 1)
				v = -2147483647L - 1;
			printf("strtol %d %d %ld %ld\n", i, base, v, (long)(end - digits[i]));
		}
	}
	for (i = 0; i < 300; i++) {
		v = (long)rnd(30000) << 16;
		v ^= rnd(30000);
		if (rnd(2))
			v = -v;
		if (rnd(3) == 0)
			v = rnd(32767) - 16000;
		sprintf(b, "%ld", v);
		printf("ato %s %ld %lx", b, atol(b), (long)strtoul(b, (char **)0, 10) & 0xffffffffL);
		if (v >= -32768L && v <= 32767L)
			printf(" %ld", (long)atoi(b));
		printf("\n");
	}
}

void
sorting()
{
	static long n[300];
	static char names[60][8];
	static char *v[60];
	int i, len, round;

	for (round = 0; round < 20; round++) {
		len = rnd(300);
		for (i = 0; i < len; i++)
			n[i] = rnd(round < 5 ? 3 : 30000) - (round < 3 ? 0 : 1000);
		qsort((char *)n, len, sizeof n[0], cmpi);
		printf("qsort %d:", len);
		for (i = 0; i < len; i += 7)
			printf(" %ld", n[i]);
		printf("\n");
		for (i = 1; i < len; i++)
			if (n[i - 1] > n[i])
				printf("unsorted at %d\n", i);
		for (i = 0; i < 60; i++) {
			word(names[i], 6, "abz");
			v[i] = names[i];
		}
		qsort((char *)v, 60, sizeof v[0], cmps);
		printf("names");
		for (i = 0; i < 60; i += 5)
			printf(" %s", v[i]);
		printf("\n");
	}
}

void
ctypes()
{
	int c;

	for (c = -1; c < 128; c++)
		printf("%d %d%d%d%d%d%d%d%d%d%d%d %d %d\n", c, !!isalpha(c), !!isupper(c), !!islower(c), !!isdigit(c),
		    !!isxdigit(c), !!isspace(c), !!ispunct(c), !!isalnum(c), !!isprint(c), !!isgraph(c), !!iscntrl(c),
		    c >= 0 ? toupper(c) : -1, c >= 0 ? tolower(c) : -1);
}

int
main()
{
	int i;

	seed = 1;
	for (i = 0; i < 300; i++)
		strings();
	for (i = 0; i < 100; i++)
		memory();
	numbers();
	sorting();
	ctypes();
	printf("abs %d %d\n", abs(-5), abs(17));
	printf("end\n");
	return (0);
}
