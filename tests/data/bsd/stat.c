/* stat, lstat, fstat, chmod, fchmod, chown, fchown, chflags, fchflags, mknod of a plain file */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>

struct stat st, st2, dst;

main()
{
	int fd, fds[2];

	chdir("/tmp");
	umask(0);
	unlink("f");
	unlink("l");
	fd = open("f", O_RDWR|O_CREAT, 0640);
	write(fd, "12345", 5);
	c("stat", stat("f", &st));
	p("type", (long)(st.st_mode & S_IFMT));
	p("mode", (long)(st.st_mode & 07777));
	p("nlink", (long)st.st_nlink);
	p("uid", (long)st.st_uid);
	stat(".", &dst);
	p("group of the directory", (long)(st.st_gid == dst.st_gid));
	p("size", st.st_size);
	p("blksize", st.st_blksize);
	p("blocks", st.st_blocks);
	p("flags", (long)st.st_flags);
	c("fstat", fstat(fd, &st2));
	p("same file", (long)(st.st_ino == st2.st_ino && st.st_dev == st2.st_dev));
	c("stat missing", stat("none", &st));
	c("fstat closed", fstat(17, &st));
	c("stat efault", stat("f", (struct stat *)0x8000));

	symlink("f", "l");
	stat("l", &st);
	p("stat follows", (long)((st.st_mode & S_IFMT) == S_IFREG));
	lstat("l", &st);
	p("lstat does not", (long)((st.st_mode & S_IFMT) == S_IFLNK));
	p("size of link", st.st_size);
	c("lstat missing", lstat("none", &st));

	c("chmod", chmod("f", 04751));
	stat("f", &st);
	p("mode", (long)(st.st_mode & 07777));
	c("fchmod", fchmod(fd, 0600));
	stat("f", &st);
	p("mode", (long)(st.st_mode & 07777));
	c("chmod missing", chmod("none", 0));

	c("chown", chown("f", 7, 8));
	stat("f", &st);
	p("uid", (long)st.st_uid);
	p("gid", (long)st.st_gid);
	c("fchown", fchown(fd, -1, 9));
	stat("f", &st);
	p("uid", (long)st.st_uid);
	p("gid", (long)st.st_gid);
	c("chown link", chown("l", 11, 12));
	lstat("l", &st);
	p("uid of link", (long)st.st_uid);
	stat("l", &st);
	p("uid of file", (long)st.st_uid);
	c("chown missing", chown("none", 0, 0));
	chown("f", 0, 0);

	c("chflags", chflags("f", UF_APPEND));
	stat("f", &st);
	p("flags", (long)st.st_flags);
	c("open not appending", open("f", O_WRONLY, 0));
	c("truncate append only", truncate("f", 0L));
	c("unlink append only", unlink("f"));
	c("open appending", close(open("f", O_WRONLY|O_APPEND, 0)));
	c("fchflags", fchflags(fd, UF_IMMUTABLE));
	c("open immutable", open("f", O_WRONLY|O_APPEND, 0));
	c("rename immutable", rename("f", "f2"));
	c("fchflags", fchflags(fd, 0));
	close(fd);

	c("mknod file", mknod("n", S_IFREG|0644, 0));
	c("mknod again", mknod("n", S_IFREG|0644, 0));
	stat("n", &st);
	p("mode", (long)st.st_mode);

	pipe(fds);
	write(fds[1], "abc", 3);
	c("fstat pipe", fstat(fds[0], &st));
	p("size", st.st_size);
	c("stat null", stat("/dev/null", &st));
	p("type", (long)(st.st_mode & S_IFMT));
	unlink("f");
	unlink("l");
	unlink("n");
	exit(0);
}
