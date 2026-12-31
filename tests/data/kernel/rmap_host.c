/* host driver of the real usr/src/sys/sys/subr_rmap.c (tests/test_coremap.py): random malloc, malloc3 and mfree
 * as the kernel does them, checked against a model of the memory by clicks */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned short u16;
struct mapent { u16 m_size, m_addr; };
struct map { struct mapent *m_map, *m_limit; char *m_name; };
u16 malloc_(), malloc3();
extern struct map coremap[1], swapmap[1];

#define	FIRST	2688
#define	LAST	65472
#define	NA	40

static struct mapent ent[400];
static int owner[65536], cleared[65536];
static struct alloc { unsigned a, size; } al[NA];	/* size in clicks as the kernel remembers it */

#define	PAGES(n)	(((n) + 63) & ~63u)

static void fail(const char *what, long x) { printf("FAIL %s %ld\n", what, x); exit(1); }

void kclear(unsigned short a, unsigned short n) { unsigned i; for (i = 0; i < n; i++) cleared[a + i]++; }

static void take(int id, unsigned a, unsigned size)
{
	unsigned i;
	if (a % 64 || a < FIRST || a + PAGES(size) > LAST) fail("place", a);
	for (i = a; i < a + PAGES(size); i++) {
		if (owner[i]) fail("given twice", i);
		owner[i] = id;
		if (cleared[i] != (i >= a + size)) fail("tail cleared", i);
	}
}

static void give(int id, unsigned a, unsigned n)		/* clicks [a, a+n) as mfree() sees them */
{
	unsigned i;
	for (i = PAGES(a); i < PAGES(a + n); i++) {
		if (owner[i] != id) fail("freed what was not there", i);
		owner[i] = 0;
	}
}

static unsigned count_map(void)
{
	struct mapent *e; unsigned s = 0;
	for (e = ent; e->m_size; e++) {
		unsigned i;
		for (i = e->m_addr; i < (unsigned)e->m_addr + e->m_size; i++) if (owner[i]) fail("free and owned", i);
		if (e->m_addr % 64 || e->m_size % 64) fail("map not in pages", e->m_addr);
		s += e->m_size;
	}
	return s;
}

static unsigned rnd(unsigned n) { return (unsigned)(rand() >> 3) % n; }

int main(int argc, char **argv)
{
	int step, i;
	unsigned long done[6] = { 0 };

	srand(atoi(argv[1]));
	coremap[0].m_map = ent; coremap[0].m_limit = ent + 399; coremap[0].m_name = "coremap";
	mfree(coremap, (u16)(LAST - FIRST), (u16)FIRST);
	for (step = 0; step < 40000; step++) {
		int k = rnd(NA);
		struct alloc *p = &al[k];
		if (!p->size) {
			unsigned size = 1 + rnd(rnd(4) ? 200 : 3000), a;
			memset(cleared, 0, sizeof cleared);
			if (k + 2 < NA && !al[k + 1].size && !al[k + 2].size && rnd(3) == 0) {
				u16 r[3];
				unsigned s2 = rnd(2) ? 0 : 1 + rnd(300);
				if (!malloc3(coremap, (u16)size, (u16)s2, (u16)64, r)) continue;
				take(k + 1, r[0], size); al[k].a = r[0]; al[k].size = size;
				if (s2) { take(k + 2, r[1], s2); al[k + 1].a = r[1]; al[k + 1].size = s2; }
				take(k + 3, r[2], 64); al[k + 2].a = r[2]; al[k + 2].size = 64;
				done[0]++;
				continue;
			}
			a = malloc_(coremap, (u16)size);
			if (!a) continue;
			take(k + 1, a, size); p->a = a; p->size = size;
			done[1]++;
		} else switch (rnd(3)) {
		case 0:						/* all of it */
			mfree(coremap, (u16)p->size, (u16)p->a);
			give(k + 1, p->a, p->size); p->size = 0; done[2]++;
			break;
		case 1: {					/* expand() smaller: the tail */
			unsigned n = rnd(p->size);		/* new size, 0 too */
			mfree(coremap, (u16)(p->size - n), (u16)(p->a + n));
			give(k + 1, p->a + n, p->size - n); p->size = n; done[3]++;
			break;
		}
		default: {					/* a stack smaller: whole pages in front */
			unsigned n;
			if (p->size % 64 || p->size < 128) continue;
			n = 64 * (1 + rnd(p->size / 64 - 1));
			mfree(coremap, (u16)n, (u16)p->a);
			give(k + 1, p->a, n); p->a += n; p->size -= n; done[4]++;
			break;
		}
		}
		if (step % 64 == 0) count_map();
	}
	for (i = 0; i < NA; i++)
		if (al[i].size) { mfree(coremap, (u16)al[i].size, (u16)al[i].a); give(i + 1, al[i].a, al[i].size); }
	if (ent[0].m_addr != FIRST || ent[0].m_size != LAST - FIRST || ent[1].m_size) fail("not all free", ent[0].m_size);
	printf("ok %lu %lu %lu %lu %lu\n", done[0], done[1], done[2], done[3], done[4]);
	return 0;
}
