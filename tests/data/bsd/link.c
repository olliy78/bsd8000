/* link, unlink, symlink, readlink, rename */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>

struct stat st;
char b[80];

main()
{
	int fd, n;

	chdir("/tmp");
	mkdir("L", 0777);
	chdir("L");
	fd = open("a", O_WRONLY|O_CREAT, 0666);
	write(fd, "abc", 3);
	close(fd);

	c("link", link("a", "b"));
	stat("b", &st);
	p("nlink", (long)st.st_nlink);
	c("link exists", link("a", "b"));
	c("link missing", link("none", "c"));
	c("unlink", unlink("b"));
	c("unlink again", unlink("b"));
	stat("a", &st);
	p("nlink", (long)st.st_nlink);

	c("symlink", symlink("a", "s"));
	c("symlink exists", symlink("a", "s"));
	n = readlink("s", b, sizeof b);
	c("readlink", n);
	b[n] = 0;
	s("target", b);
	c("readlink short", readlink("s", b, 0));
	c("readlink file", readlink("a", b, sizeof b));
	stat("s", &st);
	p("size through link", st.st_size);
	symlink("/tmp/L/a", "abs");
	symlink("../L/./a", "rel");
	stat("abs", &st);
	p("absolute", st.st_size);
	stat("rel", &st);
	p("relative", st.st_size);
	symlink("loop2", "loop1");
	symlink("loop1", "loop2");
	c("loop", stat("loop1", &st));
	symlink("nowhere", "dangling");
	c("dangling", stat("dangling", &st));
	c("create exclusive", open("dangling", O_WRONLY|O_CREAT|O_EXCL, 0666));
	c("lstat dangling", lstat("dangling", &st));
	mkdir("d", 0777);
	symlink("d", "sd");
	c("through directory link", close(open("sd/x", O_WRONLY|O_CREAT, 0666)));
	c("there", stat("d/x", &st));

	c("rename", rename("a", "c"));
	c("old name", stat("a", &st));
	c("new name", stat("c", &st));
	c("rename onto", rename("c", "d/x"));
	stat("d/x", &st);
	p("size", st.st_size);
	c("rename missing", rename("none", "c"));
	c("rename into itself", rename("d", "d/y"));
	c("rename file onto dir", rename("d/x", "d"));
	c("rename dir onto file", rename("d", "s"));
	c("rename dot", rename(".", "q"));
	c("rename link", rename("s", "s2"));
	n = readlink("s2", b, sizeof b);
	c("still a link", n);
	c("rename dir", rename("d", "e"));
	c("in it", stat("e/x", &st));
	mkdir("full", 0777);
	close(open("full/y", O_WRONLY|O_CREAT, 0666));
	c("rename onto full dir", rename("e", "full"));

	unlink("full/y");
	rmdir("full");
	unlink("e/x");
	rmdir("e");
	unlink("s2");
	unlink("sd");
	unlink("abs");
	unlink("rel");
	unlink("loop1");
	unlink("loop2");
	unlink("dangling");
	chdir("..");
	c("empty again", rmdir("L"));
	exit(0);
}
