/*
 * many processes, more than memory holds: each holds data and a stack of its own, waits and checks them
 * ("free ADDRESS" sums a resource map of the kernel through /dev/kmem: ADDRESS of _coremap or _swapmap)
 */
#include "t.h"

int	ok = 1;

long
mapfree(addr)
	unsigned addr;
{
	struct { unsigned size, addr; } e;
	unsigned m;
	long sum = 0;
	int fd;

	fd = open("/dev/kmem", 0);
	lseek(fd, (long)addr, 0);
	read(fd, &m, 2);
	for (;;) {
		lseek(fd, (long)m, 0);
		if (read(fd, &e, 4) != 4 || e.size == 0)
			break;
		sum += e.size;
		m += 4;
	}
	close(fd);
	return (sum);
}

unsigned
number(s)
	char *s;
{
	unsigned v = 0;

	for (; *s; s++)
		v = v * 16 + (*s > '9' ? *s - 'a' + 10 : *s - '0');
	return (v);
}

unsigned size;
int	most, made, failed, bad;
long	swapped;

/* make the processes, let them check their memory, collect them */
processes(swapmapat)
	unsigned swapmapat;
{
	int go[2], back[2], pid, n, i;
	long swap0;
	char c, *p;

	swap0 = mapfree(swapmapat);
	pipe(go);
	pipe(back);
	p = sbrk(size);
	for (n = 0; n < most; n++) {
		fill(p, size, n);
		pid = fork();
		if (pid < 0) {
			failed = errno;
			break;
		}
		if (pid == 0) {
			char local[600];

			close(go[1]);
			fill(local, sizeof local, n);
			write(back[1], "r", 1);
			read(go[0], &c, 1);	/* until the parent closes */
			c = wrong(p, size, n) == 0 && wrong(local, sizeof local, n) == 0;
			fill(p, size, n + 1);
			write(back[1], c ? "y" : "n", 1);
			exit(0);
		}
		while (read(back[0], &c, 1) == 1 && c != 'r')
			bad++;
	}
	made = n;
	swapped = swap0 - mapfree(swapmapat);
	close(go[0]);
	close(go[1]);
	close(back[1]);
	while (read(back[0], &c, 1) == 1)
		if (c != 'y')
			bad++;
	for (i = 0; i < n; i++)
		if (status() != 0)
			bad++;
	close(back[0]);
	sbrk(-size);
	sleep(2);
}

/*
 * twice: what is free after the second time is what was free after the first (process 1 may have
 * been swapped out meanwhile and stays so, so the state before the first time does not count)
 */
main(argc, argv)
char **argv;
{
	unsigned coreat = number(argv[1]), swapat = number(argv[2]);
	long core1, swap1, core2, swap2;

	size = number(argv[3]);
	most = number(argv[4]);
	processes(swapat);
	core1 = mapfree(coreat);
	swap1 = mapfree(swapat);
	printf("processes %d, then %d\n", made, failed);
	printf("swap used %ld\n", swapped);
	fflush(stdout);
	processes(swapat);
	core2 = mapfree(coreat);
	swap2 = mapfree(swapat);
	check("each process kept its own data", bad == 0, (long)bad);
	check("as many the second time", made == most, (long)made);
	check("all memory is free again", core2 == core1, core1 - core2);
	check("all swap is free again", swap2 == swap1, swap1 - swap2);
	exit(0);
}
