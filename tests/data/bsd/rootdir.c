/* the directories of a root given with -r stay visible beside the private /tmp and /usr/tmp of the run */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/dir.h>
#include <sys/file.h>

struct stat st, at;
char block[DIRBLKSIZ];

main()
{
	register struct direct *d;
	register int fd, n, i;
	long ino;

	c("stat /usr/include/probe", stat("/usr/include/probe", &st));
	p("size", (long)st.st_size);
	c("stat /usr/tmp", stat("/usr/tmp", &st));
	c("create in /usr/tmp", close(open("/usr/tmp/x", O_WRONLY|O_CREAT, 0666)));
	/* the inode in the listing of / is that of stat: pwd needs it */
	stat("/usr", &at);
	ino = 0;
	fd = open("/", O_RDONLY, 0);
	while ((n = read(fd, block, DIRBLKSIZ)) > 0)
		for (i = 0; i < n; i += d->d_reclen) {
			d = (struct direct *)(block + i);
			if (d->d_ino && d->d_namlen == 3 && d->d_name[0] == 'u' && d->d_name[1] == 's')
				ino = d->d_ino;
		}
	p("same inode", (long)(ino == (long)at.st_ino));
	exit(0);
}
