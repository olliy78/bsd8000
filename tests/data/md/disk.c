/*
 * The disk driver from user programs (tests/test_md_root.py), a variant of the kernel with mdfail, mdscratch and
 * mdnbounce[] in md.c.  "disk fs", "disk raw", "disk eio MDFAIL", "disk kmem ADDRESS"; the addresses are
 * hexadecimal.  Unit 5 is a scratch drive for raw transfers, unit 6 has a file system.
 */
#include "t.h"

extern	long lseek();

#define	BIG	24576

char	store[30720];		/* a page to align in, 100 bytes and BIG */

unsigned
number(s)
	char *s;
{
	unsigned v = 0;

	for (; *s; s++)
		v = v * 16 + (*s > '9' ? *s - 'a' + 10 : *s - '0');
	return (v);
}

/* byte i of the pattern of `seed' */
put(p, n, seed)
	register char *p;
	unsigned n, seed;
{
	register unsigned i;

	for (i = 0; i < n; i++)
		*p++ = i * 7 + (i >> 8) + seed;
}

int
good(p, n, seed)
	register char *p;
	unsigned n, seed;
{
	register unsigned i;

	for (i = 0; i < n; i++)
		if (*p++ != (char)(i * 7 + (i >> 8) + seed))
			return (0);
	return (1);
}

clear(p, n)
	register char *p;
	register unsigned n;
{
	while (n--)
		*p++ = 0;
}

/* write and read back `n' bytes of `b' at `sector' */
transfer(fd, name, sector, b, n, seed)
	char *name, *b;
	long sector;
	unsigned n, seed;
{
	int w, r;

	put(b, n, seed);
	lseek(fd, sector * 512, 0);
	w = write(fd, b, n);
	clear(b, n);
	lseek(fd, sector * 512, 0);
	r = read(fd, b, n);
	check(name, w == n && r == n && good(b, n, seed), (long)errno);
}

/* does call give -1 with errno e */
#define	FAILS(name, call, e)	(errno = 0, check(name, (call) == -1 && errno == (e), (long)errno))

raw()
{
	register char *b;
	int fd, i, pid, st, bad;

	b = store + (4096 - ((unsigned)store & 4095));
	fd = open("/dev/rmd5c", 2);
	check("open raw", fd >= 0, (long)errno);
	transfer(fd, "raw aligned", (long)8, b, 16384, 1);
	transfer(fd, "raw unaligned", (long)100, b + 100, 8192, 2);
	transfer(fd, "raw over a page boundary", (long)200, b + 4096 - 256, 512, 3);

	/*
	 * Six processes that stay in memory side by side: their images lie over several boundaries of 64 KB, and a
	 * buffer that is not aligned to a sector then has a sector across one.
	 */
	bad = 0;
	for (i = 0; i < 6; i++) {
		int up[2], down[2];
		char c;

		pipe(up);
		pipe(down);
		pid = fork();
		if (pid == 0) {
			int k, f = open("/dev/rmd5c", 2);

			close(down[1]);
			put(b + 100, BIG, i);
			lseek(f, (1000L + i * 64) * 512, 0);
			k = write(f, b + 100, BIG) == BIG;
			clear(b + 100, BIG);
			lseek(f, (1000L + i * 64) * 512, 0);
			k = k && read(f, b + 100, BIG) == BIG && good(b + 100, BIG, i);
			c = k ? 'y' : 'n';
			write(up[1], &c, 1);
			read(down[0], &c, 1);		/* until the parent closes */
			exit(0);
		}
		close(down[0]);
		close(up[1]);
		if (pid < 0 || read(up[0], &c, 1) != 1 || c != 'y')
			bad++;
		close(up[0]);
		/* down[1] stays open: the child keeps its memory until this process exits */
	}
	check("raw from six processes", bad == 0, (long)bad);

	lseek(fd, 15999L * 512, 0);
	check("read over the end", read(fd, b, 1024) == 512 && read(fd, b, 512) == 0, (long)errno);
	lseek(fd, 16001L * 512, 0);
	FAILS("read behind the end", read(fd, b, 512), EINVAL);
	put(b, 1024, 4);
	lseek(fd, 15999L * 512, 0);
	check("write over the end", write(fd, b, 1024) == 512, (long)errno);
	lseek(fd, 512L, 0);
	FAILS("write of sector 1", write(fd, b, 512), EROFS);
	lseek(fd, 0L, 0);
	FAILS("write over sector 1", write(fd, b, 1024), EROFS);
	lseek(fd, 512L, 0);
	check("read of sector 1", read(fd, b, 512) == 512, (long)errno);
	lseek(fd, 0L, 0);
	FAILS("odd address", read(fd, b + 1, 512), EINVAL);
	FAILS("part of a sector", read(fd, b, 700), EINVAL);
	lseek(fd, 100L, 0);
	FAILS("odd offset", read(fd, b, 512), EINVAL);
	close(fd);
	fd = open("/dev/md5c", 2);
	check("open block", fd >= 0, (long)errno);
	transfer(fd, "block 5000 bytes", (long)3000, b + 2, 5000, 5);
	close(fd);
}

files()
{
	int fd, i, ok;

	fd = creat("/tmp/big", 0666);
	ok = fd >= 0;
	for (i = 0; i < 24; i++) {		/* 192 KB: more than the buffer cache */
		put(store, 8192, i);
		ok = ok && write(fd, store, 8192) == 8192;
	}
	close(fd);
	sync();
	check("write 192 KB into a file", ok, (long)errno);
	fd = open("/tmp/big", 0);
	for (ok = 1, i = 0; i < 24; i++) {
		clear(store, 8192);
		ok = ok && read(fd, store, 8192) == 8192 && good(store, 8192, i);
	}
	check("read it back", ok, (long)errno);
	close(fd);
}

poke(at, v)
	unsigned at;
	int v;
{
	int fd;

	fd = open("/dev/kmem", 1);
	lseek(fd, (long)at, 0);
	check("set the switch", write(fd, (char *)&v, 2) == 2, (long)errno);
	close(fd);
}

/* errors of the U880 under a mounted file system (unit 6): mdfail sends the message to a unit without a drive */
eio(at)
	unsigned at;
{
	int fd, rfd;

	check("mount", mount("/dev/md6a", "/mnt", 0) == 0, (long)errno);
	fd = open("/mnt/big", 0);
	check("read before", fd >= 0 && read(fd, store, 1024) == 1024 && good(store, 1024, 0), (long)errno);
	rfd = open("/dev/rmd5c", 0);
	poke(at, 1);
	lseek(fd, 40L * 1024, 0);
	FAILS("EIO from the file system", read(fd, store, 1024), EIO);
	FAILS("EIO from the raw disk", read(rfd, store, 512), EIO);
	poke(at, 0);
	lseek(fd, 0L, 0);
	check("read the whole file afterwards", read(fd, store, 8192) == 8192 && good(store, 8192, 0), (long)errno);
	lseek(fd, 40L * 1024, 0);
	check("read the failed block", read(fd, store, 8192) == 8192 && good(store, 8192, 5), (long)errno);
	close(fd);
	close(rfd);
	check("umount", umount("/dev/md6a") == 0, (long)errno);
}

memory(at)
	unsigned at;
{
	int k, m;
	long v, w;

	k = open("/dev/kmem", 2);
	m = open("/dev/mem", 2);
	v = 0x12345678L;
	lseek(k, (long)at, 0);
	check("write /dev/kmem", write(k, (char *)&v, 4) == 4, (long)errno);
	lseek(m, (long)at, 0);		/* the data of the kernel lie at physical 0 */
	check("read it from /dev/mem", read(m, (char *)&w, 4) == 4 && w == v, w);
	v = 0x23456789L;
	lseek(m, (long)at, 0);
	check("write /dev/mem", write(m, (char *)&v, 4) == 4, (long)errno);
	lseek(k, (long)at, 0);
	check("read it from /dev/kmem", read(k, (char *)&w, 4) == 4 && w == v, w);
}

main(argc, argv)
	char **argv;
{
	if (strcmp(argv[1], "fs") == 0)
		files();
	else if (strcmp(argv[1], "raw") == 0)
		raw();
	else if (strcmp(argv[1], "eio") == 0)
		eio(number(argv[2]));
	else
		memory(number(argv[2]));
	sync();
	exit(0);
}
