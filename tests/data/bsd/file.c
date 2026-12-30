/* open, creat flags, read, write, lseek, dup, dup2, fcntl, readv, writev, truncate, ftruncate, utimes, access, umask,
   flock, fsync, close */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/uio.h>
#include <sys/time.h>
#include <fcntl.h>

long lseek();
char b[64];

main()
{
	int fd, fd2, n;
	struct stat st;
	struct iovec v[2];
	struct timeval tv[2];

	chdir("/tmp");
	umask(022);
	unlink("f");
	c("open missing", open("f", O_RDONLY, 0));
	fd = open("f", O_WRONLY|O_CREAT|O_EXCL, 0666);
	c("open create", fd);
	c("open excl", open("f", O_WRONLY|O_CREAT|O_EXCL, 0666));
	c("write", write(fd, "hello, world\n", 13));
	c("read writeonly", read(fd, b, 5));
	c("close", close(fd));
	c("close again", close(fd));
	c("read closed", read(fd, b, 5));
	c("open efault", open((char *)0x8000, O_RDONLY, 0));

	fd = open("f", O_RDONLY, 0);
	c("write readonly", write(fd, "x", 1));
	n = read(fd, b, 5);
	c("read", n);
	b[5] = 0;
	s("data", b);
	c("dup", fd2 = dup(fd));
	r("offset shared", lseek(fd2, 0L, L_INCR));
	c("dup2", dup2(fd, 9));
	c("dup2 bad", dup2(fd, 30));
	r("offset", lseek(9, 0L, L_INCR));
	c("getfl", fcntl(fd, F_GETFL, 0));
	c("getfd", fcntl(fd, F_GETFD, 0));
	c("setfd", fcntl(fd, F_SETFD, 1));
	c("getfd", fcntl(fd, F_GETFD, 0));
	c("getfd dup", fcntl(fd2, F_GETFD, 0));
	c("dupfd", fcntl(fd, F_DUPFD, 12));
	c("dupfd bad", fcntl(fd, F_DUPFD, 30));
	c("fcntl bad", fcntl(fd, 99, 0));
	c("fchdir file", fchdir(fd));
	close(fd);
	close(fd2);
	close(9);
	close(12);

	fd = open("f", O_WRONLY|O_APPEND, 0);
	c("getfl append", fcntl(fd, F_GETFL, 0));
	lseek(fd, 0L, L_SET);
	v[0].iov_base = "one ";
	v[0].iov_len = 4;
	v[1].iov_base = "two\n";
	v[1].iov_len = 4;
	c("writev", writev(fd, v, 2));
	c("writev many", writev(fd, v, 17));
	r("size", lseek(fd, 0L, L_XTND));
	c("fsync", fsync(fd));
	close(fd);
	fd = open("f", O_RDWR, 0);
	v[0].iov_base = b;
	v[0].iov_len = 6;
	v[1].iov_base = b + 20;
	v[1].iov_len = 30;
	c("readv", readv(fd, v, 2));
	b[6] = 0;
	s("first", b);
	b[25] = 0;
	s("second", b + 20);

	c("ftruncate", ftruncate(fd, 5L));
	fstat(fd, &st);
	p("size", st.st_size);
	c("truncate", truncate("f", 3000L));
	stat("f", &st);
	p("size", st.st_size);
	p("blocks", st.st_blocks);
	c("truncate dir", truncate("/tmp", 0L));
	c("truncate negative", truncate("f", -1L));

	c("flock", flock(fd, LOCK_EX));
	fd2 = open("f", O_RDONLY, 0);
	c("flock other", flock(fd2, LOCK_EX|LOCK_NB));
	c("unlock", flock(fd, LOCK_UN));
	c("flock other", flock(fd2, LOCK_SH|LOCK_NB));
	close(fd2);
	close(fd);

	tv[0].tv_sec = 500000000L;
	tv[0].tv_usec = 0;
	tv[1].tv_sec = 600000000L;
	tv[1].tv_usec = 0;
	c("utimes", utimes("f", tv));
	stat("f", &st);
	p("atime", st.st_atime);
	p("mtime", st.st_mtime);
	c("utimes missing", utimes("none", tv));

	p("umask", (long)umask(077));
	fd = creat_("g", 0666);
	fstat(fd, &st);
	p("mode", (long)(st.st_mode & 07777));
	close(fd);
	c("access", access("g", R_OK|W_OK));
	c("access x", access("g", X_OK));
	c("access missing", access("none", F_OK));

	/* the table of descriptors is full */
	for (n = 0; dup(0) >= 0; n++)
		;
	c("dup full", dup(0));
	p("dups", (long)n);
	c("dtablesize", getdtablesize());
	unlink("f");
	unlink("g");
	exit(0);
}

creat_(name, mode)
char *name;
int mode;
{
	return (open(name, O_WRONLY|O_CREAT|O_TRUNC, mode));
}
