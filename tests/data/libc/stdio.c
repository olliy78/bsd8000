/* stdio on files (plan M1.6).  The host builds the same file: both must print the same. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define NAME	"file.tmp"

char	data[20000];
char	back[20000];

long
sum(p, n)
char *p;
int n;
{
	long s;

	for (s = 0; n > 0; n--)
		s = s * 31 + (*p++ & 0377);
	return (s & 0x7fffffffL);
}

void
show(tag)
char *tag;
{
	FILE *f;
	int c;
	long n, s;

	if ((f = fopen(NAME, "r")) == NULL) {
		printf("%s: no file\n", tag);
		return;
	}
	for (n = s = 0; (c = getc(f)) != EOF; n++)
		s = (s * 31 + c) & 0x7fffffffL;
	printf("%s: %ld %ld eof %d err %d\n", tag, n, s, !!feof(f), !!ferror(f));
	fclose(f);
}

void
writing()
{
	FILE *f;
	int i, n, k;

	f = fopen(NAME, "w");
	printf("open %d\n", f != NULL);
	for (i = 0; i < 100; i++)
		fprintf(f, "line %d of the file %ld\n", i, i * 1000L);
	fputs("end", f);
	putc('\n', f);
	printf("tell %ld\n", ftell(f));
	printf("close %d\n", fclose(f));
	show("w");
	f = fopen(NAME, "a");
	fprintf(f, "appended %d\n", 1);
	fseek(f, 0L, 0);
	fprintf(f, "appended after a seek %d\n", 2);	/* append mode writes at the end */
	fclose(f);
	show("a");
	f = fopen(NAME, "a+");
	fseek(f, 5L, 0);
	n = fread(back, 1, 20, f);
	back[n] = 0;
	printf("a+ read %d [%s] %ld\n", n, back, ftell(f));
	fseek(f, 0L, 1);
	fputs("more", f);
	fflush(f);
	printf("a+ tell %ld\n", ftell(f));
	fclose(f);
	show("a+");
	f = fopen(NAME, "r+");
	fseek(f, 100L, 0);
	fputs("OVERWRITTEN", f);
	fseek(f, 90L, 0);
	n = fread(back, 1, 40, f);
	back[n] = 0;
	printf("r+ [%s]\n", back);
	fclose(f);
	show("r+");
	f = fopen(NAME, "w+");
	for (i = 0; i < 20000; i++)
		data[i] = ' ' + i % 95;
	printf("wrote %d\n", (int)fwrite(data, 1, 20000, f));
	rewind(f);
	printf("read %d sum %ld %ld\n", (int)fread(back, 1, 20000, f), sum(back, 20000), sum(data, 20000));
	printf("past %d eof %d\n", (int)fread(back, 1, 10, f), !!feof(f));
	clearerr(f);
	printf("cleared %d\n", !!feof(f));
	for (i = 0; i < 200; i++) {
		k = (i * 7919L) % 19000;
		n = (i * 131) % 900 + 1;
		fseek(f, (long)k, 0);
		if (fread(back, 1, n, f) != n || memcmp(back, data + k, n) != 0 || ftell(f) != (long)k + n)
			printf("seek %d %d bad\n", k, n);
		if (i % 3 == 0) {
			fseek(f, (long)-n, 1);
			memset(data + k, 'A' + i % 26, n);
			fwrite(data + k, 1, n, f);
		}
	}
	rewind(f);
	fread(back, 1, 20000, f);
	printf("final %ld %ld\n", sum(back, 20000), sum(data, 20000));
	fclose(f);
}

void
buffers()
{
	static char big[9000];
	int sizes[5], i, k, c, n;
	FILE *f;

	sizes[0] = 1;
	sizes[1] = 2;
	sizes[2] = 17;
	sizes[3] = 4096;
	sizes[4] = 9000;
	for (k = 0; k < 7; k++) {
		f = fopen(NAME, "w+");
		if (k < 5)
			setvbuf(f, big, _IOFBF, sizes[k]);
		else if (k == 5)
			setvbuf(f, (char *)0, _IONBF, 0);
		else
			setvbuf(f, big, _IOLBF, 100);
		for (i = 0; i < 1500; i++)
			fputc(i % 7 == 0 ? '\n' : 'a' + i % 26, f);
		rewind(f);
		for (n = 0; fgets(back, 5, f) != NULL; n++)
			;
		printf("buffer %d: %d lines, at %ld\n", k, n, ftell(f));
		fclose(f);
	}
	f = fopen(NAME, "r");
	c = getc(f);
	printf("unget %d %d %d\n", c, ungetc('Z', f), getc(f));
	ungetc('1', f);
	ungetc('2', f);		/* 2.11BSD takes several */
	i = getc(f);
	k = getc(f);
	printf("twice %d %d\n", i, k);
	ungetc(c, f);
	fscanf(f, "%5s", back);
	printf("scan [%s] %ld\n", back, ftell(f));
	printf("unget eof %d\n", ungetc(EOF, f));
	fseek(f, -3L, 2);
	n = fread(back, 2, 10, f);
	printf("tail %d %ld\n", n, ftell(f));
	fclose(f);
	printf("missing %d\n", fopen("no/such/file", "r") == NULL);
	f = fopen(NAME, "r");
	printf("write to reader %d %d\n", fputc('x', f) == EOF, !!ferror(f));
	f = freopen(NAME, "w", f);
	fputs("reopened\n", f);
	fclose(f);
	show("freopen");
	f = tmpfile();
	fputs("temporary\n", f);
	rewind(f);
	fgets(back, 100, f);
	printf("tmpfile %s", back);
	fclose(f);
	fflush(stdout);
	f = fdopen(1, "w");
	fprintf(f, "fdopen %d\n", fileno(stdout));
	fflush(f);
	printf("unlink %d %d\n", unlink(NAME), unlink(NAME) != 0);
}

int
main()
{
	writing();
	buffers();
	printf("end\n");
	return (0);
}
