/* chroot: the new root cannot be left, neither with .. nor with a symbolic link */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>

struct stat a, b;

main()
{
	int st;

	chdir("/tmp");
	umask(0);
	mkdir("jail", 0777);
	close(open("outside", O_WRONLY|O_CREAT, 0666));
	close(open("jail/inside", O_WRONLY|O_CREAT, 0666));
	symlink("/tmp/outside", "jail/abs");
	symlink("../outside", "jail/rel");
	symlink("/inside", "jail/good");
	symlink("../../../../inside", "jail/up");
	if (fork() == 0) {
		c("chroot", chroot("jail"));
		c("chdir", chdir("/"));
		c("inside", stat("/inside", &a));
		c("old name", stat("/tmp/outside", &b));
		c("dot dot", stat("../outside", &b));
		c("many", stat("/../../../tmp/outside", &b));
		c("absolute link", stat("abs", &b));
		c("relative link", stat("rel", &b));
		c("link to the new root", stat("good", &b));
		c("link up", stat("up", &b));
		stat("..", &b);
		stat("/", &a);
		p("dot dot of the root is the root", (long)(a.st_ino == b.st_ino));
		c("rename out", rename("inside", "../../outside2"));
		c("there", stat("/outside2", &b));
		rename("/outside2", "/inside");
		exit(0);
	}
	wait(&st);
	c("outside2 outside", stat("outside2", &b));
	c("chroot file", chroot("outside"));
	c("chroot missing", chroot("none"));
	unlink("jail/abs");
	unlink("jail/rel");
	unlink("jail/good");
	unlink("jail/up");
	unlink("jail/inside");
	unlink("outside");
	c("rmdir", rmdir("jail"));
	exit(0);
}
