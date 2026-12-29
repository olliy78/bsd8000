/* <signal.h> of the MUTOS seed (V7) with the signal mask calls of 2.11BSD
 * made empty: the programs only block signals around the creation of a
 * temporary file. */
#define NSIG 17
#define	SIGHUP	1
#define	SIGINT	2
#define	SIGQUIT	3
#define	SIGILL	4
#define	SIGTRAP	5
#define	SIGIOT	6
#define	SIGEMT	7
#define	SIGFPE	8
#define	SIGKILL	9
#define	SIGBUS	10
#define	SIGSEGV	11
#define	SIGSYS	12
#define	SIGPIPE	13
#define	SIGALRM	14
#define	SIGTERM	15
int	(*signal())();
#define	SIG_DFL	(int (*)())0
#define	SIG_IGN	(int (*)())1
#define	SIG_BLOCK		1
#define	SIG_SETMASK		3
#define	sigfillset(s)		(*(s) = -1L)
#define	sigprocmask(h, s, o)	0
#define	sigmask(m)		0L
#define	sigsetmask(m)		0L
