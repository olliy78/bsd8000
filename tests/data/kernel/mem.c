/* brk up and down, the rest of the last page, the gap, the stack up to the limit and beyond, the text */
#include "t.h"

int	data = 1;

deep(n)
{
	char b[500];

	fill(b, sizeof b, n);
	if (n > 1)
		deep(n - 1);
	if (wrong(b, sizeof b, n))
		check("stack contents", 0, (long)n);
}

forever(n)
{
	char b[1000];

	b[0] = n;
	b[999] = n;
	return (forever(n + 1) + b[0]);
}

/* run f() in a child and return its status */
in_child(f)
	int (*f)();
{
	if (fork() == 0) {
		(*f)();
		exit(0);
	}
	return (status());
}

char	*after;		/* first byte of the page behind the data */

beyond()
{
	*after = 1;
}

read_beyond()
{
	exit(*after);
}

overflow()
{
	forever(0);
}

write_text()
{
	*(int *)write_text = 0;
}

jump_gap()
{
	int (*f)();

	f = (int (*)())0xc000;
	(*f)();
}

main(argc, argv)
char **argv;
{
	char *p, *e, core[40], *rindex();
	int st;
	extern char end[];

	p = sbrk(0);
	e = (char *)(((unsigned)p + 4095) & 0xf000);
	if (e != p)
		check("rest of the last page is zero", notzero(p, e - p) == 0, notzero(p, e - p));
	check("sbrk", sbrk(30000) == p, (long)errno);
	check("new data is zero", notzero(p, 30000) == 0, notzero(p, 30000));
	fill(p, 30000, 3);
	check("sbrk down", sbrk(-29000) != (char *)-1, (long)errno);
	check("data kept", wrong(p, 1000, 3) == 0, wrong(p, 1000, 3));
	sbrk(29000);
	/* the rest of the click of the old break is the program's own */
	e = (char *)(((unsigned)p + 1000 + 63) & ~077);
	check("regrown data is zero", notzero(e, p + 30000 - e) == 0, notzero(e, p + 30000 - e));
	check("data kept after regrow", wrong(p, 1000, 3) == 0, wrong(p, 1000, 3));
	st = brk((char *)0xff00);	/* sbrk() would wrap with a large count */
	check("brk too far", st == -1 && errno == ENOMEM, (long)errno);

	after = (char *)(((unsigned)sbrk(0) + 4095) & 0xf000);
	st = in_child(beyond);
	check("write behind the data: SIGSEGV", (st & 0177) == SIGSEGV, (long)st);
	st = in_child(read_beyond);
	check("read behind the data: SIGSEGV", (st & 0177) == SIGSEGV, (long)st);
	st = in_child(jump_gap);
	check("jump into the gap: SIGSEGV", (st & 0177) == SIGSEGV, (long)st);

	sbrk(-30000);
	deep(60);		/* 30 KB of stack, grown page by page */
	check("stack grows", 1, 0L);
	st = in_child(overflow);
	check("stack overflow: SIGSEGV", (st & 0177) == SIGSEGV, (long)st);
	strcpy(core, rindex(argv[0], '/') + 1);
	strcat(core, ".core");
	check("core file", (st & 0200) && access(core, 0) == 0, (long)st);
	unlink(core);

	if (argc > 1) {		/* text and data are one space: the text is read only */
		st = in_child(write_text);
		check("write into the text: SIGSEGV", (st & 0177) == SIGSEGV, (long)st);
		unlink(core);
	}
	exit(0);
}
