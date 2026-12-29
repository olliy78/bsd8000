/* strerror() on the message table of the MUTOS seed libc.  Until plan M1.6. */
extern	char	*sys_errlist[];
extern	int	sys_nerr;

char *
strerror(n)
	int n;
{
	return (n >= 0 && n < sys_nerr ? sys_errlist[n] : "Unknown error");
}
