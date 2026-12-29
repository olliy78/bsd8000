/*
 * The file calls of 2.11BSD that V7 does not have, for the programs of the
 * object file tools on the MUTOS seed libc.  Temporary until plan M1.6.
 *
 * The sources are compiled with -DSEED_FS, which turns open() into z_open():
 * it creates files and keeps the name of each descriptor, because ftruncate()
 * and fchmod() can only be done by name in V7.
 */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/time.h>
#include <errno.h>
#undef	open

#define	NNAMES	20
#define	NAMELEN	64

static	char	names[NNAMES][NAMELEN];

long	lseek();

z_open(name, flags, mode)
	char *name;
	int flags, mode;
{
	register int fd;

	if (flags & O_CREAT) {
		if (access(name, 0) == 0) {
			if (flags & O_EXCL) {
				errno = EEXIST;
				return (-1);
			}
			if (flags & O_TRUNC) {
				if ((fd = creat(name, mode)) < 0)
					return (-1);
				close(fd);
			}
		} else {
			if ((fd = creat(name, mode)) < 0)
				return (-1);
			close(fd);
		}
	}
	fd = open(name, flags & 3);
	if (fd >= 0 && fd < NNAMES) {
		names[fd][0] = 0;
		if (strlen(name) < NAMELEN)
			strcpy(names[fd], name);
	}
	return (fd);
}

static
copy(from, to, size)
	int from, to;
	long size;
{
	char buf[512];
	register int n;

	while (size > 0) {
		n = size > 512 ? 512 : (int)size;
		if (read(from, buf, n) != n || write(to, buf, n) != n)
			return (-1);
		size -= n;
	}
	return (0);
}

/* only shortens: keep the first `size' bytes, empty the file, write them back */
ftruncate(fd, size)
	int fd;
	long size;
{
	struct stat st;
	char tmp[20];
	long pos;
	int t, n, status;

	if (fstat(fd, &st) < 0)
		return (-1);
	if (size >= st.st_size)
		return (0);
	if (fd < 0 || fd >= NNAMES || names[fd][0] == 0)
		return (-1);
	strcpy(tmp, "/tmp/ftXXXXXX");
	if ((t = mkstemp(tmp)) < 0)
		return (-1);
	unlink(tmp);
	pos = lseek(fd, 0L, 1);
	lseek(fd, 0L, 0);
	status = copy(fd, t, size);
	if (status == 0 && (n = creat(names[fd], 0666)) >= 0) {
		close(n);
		lseek(fd, 0L, 0);
		lseek(t, 0L, 0);
		status = copy(t, fd, size);
	} else
		status = -1;
	lseek(fd, pos, 0);
	close(t);
	return (status);
}

fchmod(fd, mode)
	int fd, mode;
{
	if (fd < 0 || fd >= NNAMES || names[fd][0] == 0)
		return (-1);
	return (chmod(names[fd], mode));
}

utimes(file, tv)
	char *file;
	struct timeval *tv;
{
	time_t t[2];

	t[0] = tv[0].tv_sec;
	t[1] = tv[1].tv_sec;
	return (utime(file, t));
}

/* one process, no lock */
flock(fd, how)
	int fd, how;
{
	return (0);
}

rename(from, to)
	char *from, *to;
{
	unlink(to);
	if (link(from, to) < 0)
		return (-1);
	return (unlink(from));
}
