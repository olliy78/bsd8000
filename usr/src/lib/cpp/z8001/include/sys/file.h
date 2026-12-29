/* open(2) of V7 knows only the modes 0, 1 and 2 (no O_CREAT). */
#define O_RDONLY	0
#define O_WRONLY	1
#define O_RDWR		2
#define R_OK		4
#define L_SET		0
#define O_CREAT		0		/* only in vmopen() of a named file, which cpp never does */
long	lseek();
