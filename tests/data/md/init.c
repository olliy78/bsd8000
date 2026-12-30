/* TEST ONLY (tests/test_md_root.py): /etc/init on a root on the disk: raw transfers of user memory through physio and
 * the block device of the swap partition.  System calls only.  "md init: done" after one "ok name" a check. */
#include <errno.h>

extern	int errno;
long	lseek();

char	wbuf[16384], rbuf[16384];

say(s)
	char *s;
{
	char *e;

	for (e = s; *e; e++)
		;
	write(1, s, e - s);
}

check(name, good)
	char *name;
	int good;
{
	say(good ? "ok " : "FAIL ");
	say(name);
	say("\n");
}

same(n)
	register int n;
{
	while (--n >= 0)
		if (rbuf[n] != wbuf[n])
			return (0);
	return (1);
}

clear()
{
	register int i;

	for (i = 0; i < sizeof (rbuf); i++)
		rbuf[i] = 0;
}

transfer(fd, name, sector, n)
	char *name;
	long sector;
	int n;
{
	clear();
	lseek(fd, sector * 512, 0);
	if (write(fd, wbuf, n) != n) {
		check(name, 0);
		return;
	}
	lseek(fd, sector * 512, 0);
	check(name, read(fd, rbuf, n) == n && same(n));
}

main()
{
	register int i, fd;

	open("/dev/console", 2);
	dup(0);
	dup(0);
	say("md init: start\n");
	for (i = 0; i < sizeof (wbuf); i++)
		wbuf[i] = i * 3 + (i >> 8);
	fd = open("/dev/rmd4b", 2);
	check("open raw", fd >= 0);
	transfer(fd, "raw sector", (long)0, 512);
	transfer(fd, "raw 16 KB", (long)8, 16384);
	lseek(fd, (long)0, 0);
	check("odd address", read(fd, rbuf + 1, 512) < 0 && errno == EINVAL);
	lseek(fd, (long)100, 0);
	check("odd offset", read(fd, rbuf, 512) < 0 && errno == EINVAL);
	lseek(fd, (long)0, 0);
	check("part of a sector", read(fd, rbuf, 700) < 0 && errno == EINVAL);
	lseek(fd, (long)4095 * 512, 0);
	check("end of partition", read(fd, rbuf, 1024) == 512 && read(fd, rbuf, 512) == 0);
	close(fd);
	fd = open("/dev/md4b", 2);
	check("open block", fd >= 0);
	transfer(fd, "block 5000 bytes", (long)100, 5000);
	close(fd);
	sync();
	say("md init: done\n");
	for (;;)
		pause();
}
