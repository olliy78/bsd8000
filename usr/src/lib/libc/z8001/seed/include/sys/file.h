/* open(2) of V7 knows only the modes 0, 1 and 2; see ../../fs.c for the rest */
#define O_RDONLY	0
#define O_WRONLY	1
#define O_RDWR		2
#define R_OK		4
#define L_SET		0
#define L_INCR		1
#define L_XTND		2
#ifdef SEED_FS
#define O_CREAT		01000
#define O_TRUNC		02000
#define O_EXCL		04000
#define LOCK_EX		2
#define LOCK_NB		4
#define open		z_open
#else
#define O_CREAT		0		/* only in vmopen() of a named file, which cpp never does */
#endif
long	lseek();
