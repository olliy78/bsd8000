/* sysctl, getdtablesize, statfs, sync, umask and the calls that are refused to everybody */
#include <sys/types.h>
#include <sys/mount.h>
#include <sys/socket.h>

int mib[4], len_, v[8];
char buf[300];
struct statfs sf;

get(a, b, size)
{
	mib[0] = a;
	mib[1] = b;
	len_ = size;
	return (__sysctl(mib, 2, buf, &len_, (char *)0, 0));
}

main()
{
	int fd;

	c("ostype", get(1, 1, sizeof buf));
	s("ostype", buf);
	get(1, 2, sizeof buf);
	s("release", buf);
	get(1, 8, sizeof buf);
	p("argmax", (long)*(int *)buf);
	get(6, 1, sizeof buf);
	s("machine", buf);
	get(6, 7, sizeof buf);
	p("pagesize", (long)*(int *)buf);
	c("buffer too small", get(1, 1, 2));
	p("size", (long)len_);
	c("unknown", get(1, 99, 2));
	c("unknown top", get(9, 1, 2));
	c("efault", __sysctl((int *)0x8000, 2, buf, &len_, (char *)0, 0));

	mib[0] = 1;
	mib[1] = 10;
	c("set hostname", __sysctl(mib, 2, (char *)0, (int *)0, "testhost", 8) < 0 ? -1 : 0);
	get(1, 10, sizeof buf);
	s("hostname", buf);
	mib[1] = 1;
	c("set ostype", __sysctl(mib, 2, (char *)0, (int *)0, "X", 1));

	c("getdtablesize", getdtablesize());
	c("statfs", statfs("/", &sf));
	p("bsize", (long)sf.f_bsize);
	s("on", sf.f_mntonname);
	p("blocks", (long)(sf.f_blocks > 0 && sf.f_bfree <= sf.f_blocks));
	c("statfs missing", statfs("/nowhere", &sf));
	c("fstatfs closed", fstatfs(9, &sf));
	c("profil", profil(buf, 100, 0, 0));
	exit(0);
}
