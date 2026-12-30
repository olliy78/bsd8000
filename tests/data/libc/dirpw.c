/*
 * Directories, the password and group files, popen() and system() (plan M1.6).  /etc holds the files of the test, /bin
 * the shell and the commands of the tree.
 */
#include <stdio.h>
#include <string.h>
#include <signal.h>
#include <pwd.h>
#include <grp.h>
#include <sys/types.h>
#include <sys/param.h>
#include <sys/stat.h>
#include <sys/dir.h>

extern int errno;
extern char *getwd();
extern int alphasort();

int
everything(d)
struct direct *d;
{
	return (strcmp(d->d_name, ".") != 0 && strcmp(d->d_name, "..") != 0);
}

void
directories()
{
	DIR *d;
	struct direct *e, **list;
	char name[64], where[1024];
	long at;
	int i, n, count;
	long sum;

	printf("mkdir %d\n", mkdir("dir", 0755));
	for (i = 0; i < 120; i++) {
		sprintf(name, "dir/file%d%.*s", i, i % 40, "........................................");
		close(creat(name, 0644));
	}
	d = opendir("dir");
	printf("opendir %d\n", d != NULL);
	for (count = 0, sum = 0; (e = readdir(d)) != NULL; count++)
		sum += e->d_namlen + (e->d_namlen != strlen(e->d_name) ? 100000L : 0);
	printf("entries %d names %ld\n", count, sum);
	rewinddir(d);
	for (i = 0; i < 70; i++)
		readdir(d);
	at = telldir(d);
	e = readdir(d);
	strcpy(name, e->d_name);
	for (i = 0; i < 20; i++)
		readdir(d);
	seekdir(d, at);
	e = readdir(d);
	printf("seekdir %d\n", e != NULL && strcmp(e->d_name, name) == 0);
	closedir(d);
	n = scandir("dir", &list, everything, alphasort);
	printf("scandir %d %s %s %s\n", n, list[0]->d_name, list[1]->d_name, list[n - 1]->d_name);
	chdir("dir");
	mkdir("sub", 0755);
	chdir("sub");
	printf("getwd %s\n", getwd(where) ? where : "failed");
	chdir("../..");
}

void
showpw(p)
struct passwd *p;
{
	if (p)
		printf(" %s:%d:%d:%s:%s:%s\n", p->pw_name, (int)p->pw_uid, (int)p->pw_gid, p->pw_gecos, p->pw_dir, p->pw_shell);
	else
		printf(" none\n");
}

void
users()
{
	struct passwd *p;
	struct group *g;
	char **m;

	setpwent();
	while ((p = getpwent()) != NULL)
		showpw(p);
	endpwent();
	showpw(getpwnam("tester"));
	showpw(getpwnam("nobody-here"));
	showpw(getpwuid((uid_t)0));
	showpw(getpwuid((uid_t)4711));
	setgrent();
	while ((g = getgrent()) != NULL) {
		printf("%s %d:", g->gr_name, (int)g->gr_gid);
		for (m = g->gr_mem; *m; m++)
			printf(" %s", *m);
		printf("\n");
	}
	endgrent();
	g = getgrnam("staff");
	printf("staff %d\n", g ? (int)g->gr_gid : -1);
	g = getgrgid((gid_t)0);
	printf("gid 0 %s\n", g ? g->gr_name : "none");
}

void
shells()
{
	FILE *f;
	char line[100];
	int st, i;
	long n;

	fflush(stdout);
	i = system("echo from system; exit 0");
	printf("system %d\n", i);
	fflush(stdout);
	st = system("exit 7");
	printf("status %d\n", st >> 8);
	printf("signal %d\n", system("kill -9 $$") & 0177);
	f = popen("echo one; echo two", "r");
	while (fgets(line, sizeof line, f))
		printf("popen got %s", line);
	printf("pclose %d\n", pclose(f));
	f = popen("sort >sorted", "w");
	for (i = 0; i < 3; i++)
		fprintf(f, "%c line\n", "cab"[i]);
	printf("pclose %d\n", pclose(f));
	f = fopen("sorted", "r");
	while (fgets(line, sizeof line, f))
		printf("sorted %s", line);
	fclose(f);
	/* more than the pipe holds */
	f = popen("wc -c >count", "w");
	for (n = 0; n < 30000L; n++)
		putc('x', f);
	pclose(f);
	f = fopen("count", "r");
	fgets(line, sizeof line, f);
	printf("count %s", line);
}

int
main()
{
	directories();
	users();
	shells();
	printf("end\n");
	return (0);
}
