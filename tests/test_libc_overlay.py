"""longjmp across overlays (plan M1.6): the side table of the overlay thunks is cut back to where it was at setjmp, and
the overlay of the target is mapped again -- also out of a handler on an alternate stack; and alloca()."""
import pytest

import libcutil

pytestmark = pytest.mark.system

FILES = {
    "main.c": """
#include <stdio.h>
#include <setjmp.h>
#include <signal.h>
jmp_buf env, low;
char alt[4096];

int
handler(sig)
int sig;
{
	longjmp(env, sig);
}

int
main()
{
	struct sigaltstack ss;
	struct sigaction sa;
	long sum;
	int i;

	for (sum = 0, i = 0; i < 300; i++)	/* more than the table has entries */
		sum += ina(i % 5 + 1);
	printf("direct %ld\\n", sum);
	for (sum = 0, i = 0; i < 300; i++)
		sum += inbase(i % 5 + 1);
	printf("to the base %ld\\n", sum);
	ss.ss_base = alt;
	ss.ss_size = sizeof alt;
	ss.ss_flags = 0;
	sigaltstack(&ss, (struct sigaltstack *)0);
	sa.sa_handler = handler;
	sa.sa_mask = 0;
	sa.sa_flags = SA_ONSTACK;
	sigaction(SIGUSR1, &sa, (struct sigaction *)0);
	for (sum = 0, i = 0; i < 200; i++)
		sum += insignal();
	printf("alternate stack %ld\\n", sum);
	printf("after %d %d\\n", ina2(), stacks(200));
	return (0);
}

int
inbase(v)
int v;
{
	int r;

	if ((r = _setjmp(low)) == 0)
		inb2(v);
	return (r);
}

/* alloca(): blocks of different size, still there after other calls */
int
stacks(n)
int n;
{
	char *p, *q, *alloca();
	int i, bad;

	p = alloca(n);
	for (i = 0; i < n; i++)
		p[i] = i;
	q = alloca(1001);
	for (i = 0; i <= 1000; i++)
		q[i] = -1;
	bad = q + 1001 > p && q < p + n;
	ina2();
	for (i = 0; i < n; i++)
		if ((p[i] & 0377) != (i & 0377))
			bad++;
	return (bad);
}
""",
    "a.c": """
#include <setjmp.h>
#include <signal.h>
extern jmp_buf env;

/* sets the target in this overlay and jumps to it from the other one */
int
ina(v)
int v;
{
	register int keep;
	int r;

	keep = v + 10;
	if ((r = setjmp(env)) == 0)
		inb(v);
	return (r + keep);
}

int
ina2()
{
	return (4711);
}

int
insignal()
{
	int r;

	if ((r = setjmp(env)) == 0) {
		inraise();
		return (0);
	}
	return (r == SIGUSR1);
}
""",
    "b.c": """
#include <setjmp.h>
#include <signal.h>
extern jmp_buf env, low;

int
inb(v)
int v;
{
	longjmp(env, v);
}

int
inb2(v)
int v;
{
	_longjmp(low, v);
}

int
inraise()
{
	kill(getpid(), SIGUSR1);
	sleep(1);
}
"""}

# ina(v) = v + (v + 10); v runs through 1 to 5 sixty times
EXPECTED = "direct 4800\nto the base 900\nalternate stack 200\nafter 4711 0\n"


def check(lib, tmp_path):
    path = lib.program("ovjmp", FILES, overlays=[["a.c"], ["b.c"]])
    work = tmp_path / "w"
    work.mkdir()
    status, out = libcutil.run(path, work, timeout=60)
    assert (status, out) == (0, EXPECTED), (status, out[-1000:])


def test_longjmp_across_overlays(tmp_path):
    check(libcutil.Libc(tmp_path), tmp_path)


def test_counter_table_not_cut_back(tmp_path):
    """a longjmp that leaves the entries of the thunks: the table overflows or the wrong overlay stays mapped"""
    lib = libcutil.Libc(tmp_path, edits={"z8001/gen/setjmp.s": [("\tcall\t__ovfix\n", "")]})
    with pytest.raises(AssertionError):
        check(lib, tmp_path)
