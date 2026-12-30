/*
 * Not for the real kernel: the calls that m8krun refuses, what never reaches the host, and what differs from PL500.
 */
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <signal.h>

struct stat st;
struct timeval tv;
int caught;

onsys()
{
	caught++;
}

main()
{
	int fd, v;
	char ch;

	chdir("/w");
	c("mount", mount("/dev/null", "/w", 0));
	c("umount", umount("/w"));
	c("reboot", reboot(0));
	c("settimeofday", settimeofday(&tv, (char *)0));
	c("adjtime", adjtime(&tv, &tv));
	c("ptrace", ptrace(0, 0, (char *)0, 0));
	c("socket", socket(1, 1, 0));
	c("socketpair", socketpair(1, 1, 0, (int *)0));
	c("setquota", setquota("/", ""));
	c("mknod device", mknod("dev", S_IFCHR|0666, 0x105));
	c("mknod block", mknod("blk", S_IFBLK|0666, 0));
	c("stat after mknod", stat("dev", &st));
	ch = 'x';
	c("sti", ioctl(0, TIOCSTI, &ch));
	c("chmod set-id", chmod("own", 06755));
	stat("own", &st);
	p("mode", (long)(st.st_mode & 07777));
	c("chown", chown("own", 1234, 5678));
	c("unlink directory", unlink("sub"));
	signal_(SIGSYS, onsys);
	c("nosys", nosys8());
	p("SIGSYS", (long)caught);
	c("rename across mounts", rename("own", "/m/own"));
	c("link across mounts", link("own", "/m/own"));
	c("rename a mount", rename("/m", "/w/m"));
	c("rmdir a mount", rmdir("/m"));
	c("unlink a mount", unlink("/m"));
	c("setuid", setuid(77));
	c("create", fd = open("as77", O_WRONLY|O_CREAT, 0666));
	fstat(fd, &st);
	p("owner", (long)st.st_uid);
	exit(0);
}
