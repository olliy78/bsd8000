/* malloc, getopt, regular expressions, crypt and assorted functions (plan M1.6); the host builds the same file. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef HOSTTEST
#include <getopt.h>
#include <unistd.h>
#include <crypt.h>
#define _REGEX_RE_COMP
#include <sys/types.h>
#include <regex.h>
#else
extern char *optarg, *crypt(), *re_comp();
extern int optind, opterr, optopt;
#endif

long	seed = 7;

int
rnd(n)
int n;
{
	seed = (seed * 1103515245L + 12345L) & 0x7fffffffL;
	return ((int)((seed >> 16) % n));
}

#define SLOTS	50

void
allocation()
{
	static char *p[SLOTS];
	static int len[SLOTS];
	int i, k, j, round, bad;
	long total;
	char *q;

	bad = 0;
	total = 0;
	for (round = 0; round < 4000; round++) {
		i = rnd(SLOTS);
		if (p[i]) {
			for (j = 0; j < len[i]; j++)
				if ((p[i][j] & 0377) != ((i * 7 + j) & 0377))
					bad++;
			if (rnd(4) == 0) {
				k = rnd(600) + 1;
				q = realloc(p[i], k);
				if (q) {
					for (j = 0; j < len[i] && j < k; j++)
						if ((q[j] & 0377) != ((i * 7 + j) & 0377))
							bad++;
					p[i] = q;
					len[i] = k;
					for (j = 0; j < k; j++)
						p[i][j] = i * 7 + j;
				}
				continue;
			}
			free(p[i]);
			total -= len[i];
			p[i] = 0;
		} else {
			k = rnd(10) == 0 ? rnd(2000) + 1 : rnd(100) + 1;
			if (total + k > 20000)
				continue;
			p[i] = rnd(5) == 0 ? calloc(1, k) : malloc(k);
			if (!p[i]) {
				bad++;
				continue;
			}
			len[i] = k;
			total += k;
			for (j = 0; j < k; j++)
				p[i][j] = i * 7 + j;
			/* overlap with any other block? */
			for (j = 0; j < SLOTS; j++)
				if (j != i && p[j] && p[i] < p[j] + len[j] && p[j] < p[i] + len[i])
					bad++;
		}
	}
	printf("malloc bad %d\n", bad);
	for (i = 0; i < SLOTS; i++)
		if (p[i])
			free(p[i]);
	q = calloc(300, 5);
	for (i = bad = 0; i < 1500; i++)
		bad += q[i] != 0;
	printf("calloc zero %d\n", bad);
	free(q);
}

void
options()
{
	static char *cases[][8] = {
		{ "p", "-a", "-b", "val", "rest", 0 },
		{ "p", "-abval", "x", 0 },
		{ "p", "-ab", "val", "--", "-a", 0 },
		{ "p", "-z", "-a", 0 },
		{ "p", "-b", 0 },
		{ "p", "plain", "-a", 0 },
		{ "p", "-", "-a", 0 },
		{ "p", "-aaa", "-cfoo", "-c", "bar", 0 },
		{ 0 }
	};
	int i, n, c;

	opterr = 0;
	for (i = 0; cases[i][0]; i++) {
		for (n = 0; cases[i][n]; n++)
			;
#ifdef HOSTTEST
		optind = 0;
#else
		optind = 1;
#endif
		printf("getopt %d:", i);
		while ((c = getopt(n, cases[i], "+ab:c:")) != -1)
			printf(" %c=%s(%d)", c, c == '?' || c == 'a' ? "" : optarg, c == '?' ? optopt : 0);
		printf(" ind %d\n", optind);
	}
}

void
expressions()
{
	static char *patterns[] = { "abc", "a.c", "ab*c", "^ab", "bc$", "^a.*c$", "[a-c]x", "[^a-c]x", "x[0-9]*y",
	    "\\(ab\\)\\1", "a\\.b", "\\*", "[]x]", "^$", "..*z" };
	static char *texts[] = { "", "abc", "xabcx", "ac", "abbbbc", "cab", "abab", "ax", "dx", "x42y", "xy", "a.b",
	    "axb", "*", "]", "xyz", "z" };
	int i, k;
	const char *e;

	for (i = 0; i < sizeof patterns / sizeof patterns[0]; i++) {
		e = re_comp(patterns[i]);
		printf("re %d %d:", i, e != 0);
		for (k = 0; k < sizeof texts / sizeof texts[0]; k++)
			printf(" %d", re_exec(texts[k]));
		printf("\n");
	}
}

void
passwords()
{
	static char *keys[] = { "", "a", "password", "longer than eight characters", "Secret1!", "\001\177x" };
	static char *salts[] = { "ab", "..", "zz", "/A", "9q" };
	int i, k;

	for (i = 0; i < sizeof keys / sizeof keys[0]; i++)
		for (k = 0; k < sizeof salts / sizeof salts[0]; k++)
			printf("crypt %d %d %s\n", i, k, crypt(keys[i], salts[k]));
}

void
assorted()
{
	static char *env[] = { "A=1", "PATH=/x", 0 };
	char b[64], *p;
	int i;

	printf("getenv %s\n", getenv("NOTTHERE") ? "?" : "none");
	setenv("BSD", "one", 0);
	setenv("BSD", "two", 0);
	p = getenv("BSD");
	printf("setenv %s\n", p);
	setenv("BSD", "three is longer", 1);
	printf("setenv %s\n", getenv("BSD"));
	unsetenv("BSD");
	printf("unset %d\n", getenv("BSD") == 0);
	strcpy(b, "abcdefgh");
	swab(b, b + 20, 8);
	b[28] = 0;
	printf("swab %s\n", b + 20);
	for (i = 0; i < 40; i++)
		b[i] = 0;
	i = atoi("123") + atoi("-7") + (int)atol("1000");
	printf("atoi %d %ld\n", i, atol("-123456789"));
	srand(1);
	i = rand();
	srand(1);
	printf("rand %d\n", rand() == i);
}

int
main()
{
	allocation();
	options();
	expressions();
	passwords();
	assorted();
	printf("end\n");
	return (0);
}
