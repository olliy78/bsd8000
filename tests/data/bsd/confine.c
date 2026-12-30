/*
 * Not for the real kernel.  Every name call on every argument: the test looks from the host whether anything outside
 * of the mounted directories has changed or was read.
 */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/time.h>

struct stat st;
struct timeval tv[2];
char b[200], t[300];
char *args[2];

main(argc, argv)
char **argv;
{
	int i, fd, n;
	register char *a;

	for (i = 1; i < argc; i++) {
		a = argv[i];
		out("== ");
		out(a);
		out("\n");
		fd = open(a, O_RDONLY, 0);
		if (fd >= 0) {
			n = read(fd, b, sizeof b - 1);
			b[n < 0 ? 0 : n] = 0;
			s("read", b);
			close(fd);
		} else
			c("open", fd);
		c("stat", stat(a, &st));
		n = readlink(a, b, sizeof b - 1);
		c("write", fd = open(a, O_WRONLY|O_TRUNC, 0));
		if (fd >= 0)
			close(fd);
		c("append", fd = open(a, O_WRONLY|O_APPEND|O_CREAT, 0666));
		if (fd >= 0) {
			write(fd, "GUEST", 5);
			close(fd);
		}
		c("truncate", truncate(a, 0L));
		c("chmod", chmod(a, 0777));
		c("chown", chown(a, 5, 5));
		c("utimes", utimes(a, tv));
		c("chflags", chflags(a, 0));
		c("link", link(a, "/w/hard"));
		unlink("/w/hard");
		c("mkdir", mkdir(join(a, "/newdir"), 0777));
		c("create", fd = open(join(a, "/newfile"), O_WRONLY|O_CREAT, 0666));
		if (fd >= 0)
			close(fd);
		c("symlink", symlink("x", join(a, "/newlink")));
		c("mknod", mknod(join(a, "/node"), 0100644, 0));
		c("into", rename("/w/own", join(a, "/own")));
		c("outof", rename(join(a, "/keep"), "/w/taken"));
		args[0] = a;
		c("exec", execv(a, args));
		c("chdir", chdir(a));
		if (stat("secret", &st) == 0)
			s("secret", "reached");
		chdir("/w");
		c("rmdir", rmdir(a));
		c("unlink", unlink(a));
		c("rename", rename(a, "/w/renamed"));
	}
	exit(0);
}

char *
join(a, c1)
register char *a, *c1;
{
	register char *d;

	for (d = t; *a; )
		*d++ = *a++;
	while (*d++ = *c1++)
		;
	return (t);
}
