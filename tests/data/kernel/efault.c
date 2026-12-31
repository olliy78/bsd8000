/* bad addresses given to the kernel give EFAULT */
#include "t.h"

main()
{
	int fd, n, p[2];
	char *gap = (char *)0xc000, *end, b[10];

	fd = open("/etc/init", 0);
	check("read into the gap", read(fd, gap, 100) == -1 && errno == EFAULT, (long)errno);
	check("write from the gap", write(1, gap, 100) == -1 && errno == EFAULT, (long)errno);
	check("open a bad name", open(gap, 0) == -1 && errno == EFAULT, (long)errno);
	check("stat into the gap", stat("/etc", gap) == -1 && errno == EFAULT, (long)errno);
	check("pipe after that", pipe(p) == 0, (long)errno);
	/* the last bytes of the data page: fine; over its end: EFAULT */
	sbrk(100);
	end = (char *)(((unsigned)sbrk(0) + 4095) & 0xf000);
	lseek(fd, 0L, 0);
	check("read up to the end of the page", read(fd, end - 7, 7) == 7, (long)errno);
	check("read over the end of the page", read(fd, end - 7, 20) == -1 && errno == EFAULT, (long)errno);
	/* more than 100 bytes go another way (uiomove) */
	check("long read over the end", read(fd, end - 100, 200) == -1 && errno == EFAULT, (long)errno);
	lseek(fd, 0L, 0);
	read(fd, b, 4);
	lseek(fd, 0L, 0);
	n = read(fd, end - 3, 3);
	lseek(fd, 0L, 0);
	n += read(fd, b + 5, 3);
	check("odd address", n == 6 && strncmp(b, b + 5, 3) == 0, (long)n);
	exit(0);
}
