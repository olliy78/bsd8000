/*
 * Not for the real kernel: a directory above the one a process stands in or holds open is renamed away and replaced
 * by a symbolic link which, followed by the host, would leave the mounted directory.
 */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/dir.h>

struct stat st;
char b[DIRBLKSIZ];

main()
{
	int fd, n;

	chdir("/w");
	mkdir("d", 0777);
	mkdir("d/e", 0777);
	fd = open("d/e", O_RDONLY, 0);
	chdir("d/e");
	c("rename", rename("/w/d", "/w/d2"));
	c("symlink", symlink("../outside", "/w/d"));
	c("open", open("secret", O_RDONLY, 0));
	c("create", open("new", O_WRONLY|O_CREAT, 0666));
	c("stat", stat(".", &st));
	c("fstat", fstat(fd, &st));
	c("fchmod", fchmod(fd, 0));
	c("fchown", fchown(fd, 5, 5));
	c("fchdir", fchdir(fd));
	n = read(fd, b, sizeof b);
	p("read of the old contents", (long)n);
	c("statfs", fstatfs(fd, (char *)b));
	chdir("/w");
	c("chroot", chroot("d2"));
	exit(0);
}
