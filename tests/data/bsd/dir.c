/* directories: mkdir, rmdir, chdir, fchdir, long names, reading a directory as a file (struct direct) */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/dir.h>
#include <sys/file.h>

long lseek();
char block[DIRBLKSIZ];
char name[80], path[400];

main()
{
	int fd, i, n;
	struct stat st;

	chdir("/tmp");
	umask(022);
	c("mkdir", mkdir("d", 0777));
	c("mkdir again", mkdir("d", 0777));
	stat("d", &st);
	p("mode", (long)st.st_mode);
	p("nlink", (long)st.st_nlink);
	c("chdir", chdir("d"));
	c("chdir missing", chdir("none"));
	list(".");
	close(open("Alpha", O_WRONLY|O_CREAT, 0666));
	close(open("a_name_of_thirty_characters_xx", O_WRONLY|O_CREAT, 0666));
	c("mkdir sub", mkdir("b_subdirectory", 0777));
	for (i = 0; i < 63; i++)
		name[i] = 'n';
	name[63] = 0;
	c("name of 63", close(open(name, O_WRONLY|O_CREAT, 0666)));
	name[63] = 'n';
	name[64] = 0;
	c("name of 64", open(name, O_WRONLY|O_CREAT, 0666));
	for (i = 0; i < 300; i++)
		path[i] = i & 1 ? '.' : '/';
	path[300] = 0;
	c("path of 300", stat(path, &st));
	c("file as directory", stat("Alpha/x", &st));
	list(".");
	stat(".", &st);
	p("size", st.st_size);
	stat("..", &st);
	p("parent is directory", (long)((st.st_mode & S_IFMT) == S_IFDIR));

	c("open for writing", open(".", O_WRONLY, 0));
	c("open creating", open("b_subdirectory", O_RDONLY|O_TRUNC, 0));
	fd = open("b_subdirectory", O_RDONLY, 0);
	c("fchdir", fchdir(fd));
	close(fd);
	list(".");
	c("back", chdir("../.."));
	c("rmdir not empty", rmdir("d"));
	c("rmdir dot", rmdir("d/."));
	c("rmdir file", rmdir("d/Alpha"));
	c("rmdir missing", rmdir("none"));
	c("unlink directory", link("d", "d2"));
	chdir("d");
	unlink("Alpha");
	unlink("a_name_of_thirty_characters_xx");
	name[63] = 0;
	unlink(name);
	c("rmdir sub", rmdir("b_subdirectory"));
	chdir("..");
	c("rmdir", rmdir("d"));
	c("gone", stat("d", &st));
	exit(0);
}

/* every entry: name, length of the record and of the name; the entries of one block fill it */
list(dirname)
char *dirname;
{
	int fd, n, off, total;
	register struct direct *d;

	fd = open(dirname, O_RDONLY, 0);
	while ((n = read(fd, block, DIRBLKSIZ)) > 0) {
		p("block", (long)n);
		for (off = 0; off < n; off += d->d_reclen) {
			d = (struct direct *)(block + off);
			if (d->d_reclen == 0)
				break;
			if (d->d_ino == 0)
				continue;
			out(" ");
			out(d->d_name);
			out(" ");
			outn((long)d->d_reclen);
			out(" ");
			outn((long)d->d_namlen);
			out("\n");
		}
	}
	close(fd);
}
