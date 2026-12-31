/* host frame for estabur(), sureg() and choverlay() of sys/sys/kern_mman.c (tests/test_coremap.py pastes the z8001
 * part of that file below): reads a case, prints the 32 mapper words and the overlay table */
#include <stdio.h>
#include <stdlib.h>
typedef unsigned short u_int16;
#define	u_int	unsigned short
#define	RO	02
#define	RW	06
#define	ED	010
#define	TX	020
#define	ACCESS	07
#define	WZ	0100
#define	PT_V	1
#define	PT_W	2
#define	PT_X	4
#include "pgword.h"
#define	NOVL	15
#define	USIZE	64
#define	ENOMEM	12
#define	ctos(x)	(((x)+63)/64)
struct text { u_int x_caddr; };
struct proc { u_int p_daddr, p_saddr; struct text *p_textp; };
struct {
	short u_uisa[32], u_uisd[32];
	int u_sep, u_error;
	struct proc *u_procp;
	struct { short uo_curov; u_int uo_ovbase, uo_dbase, uo_ov_offst[NOVL+1], uo_nseg; } u_ovdata;
} u;
static struct text text;
static struct proc proc;
static u_int words[32], table[64];
static int maxmem = 30000;
#define	MM_UOVTAB	table
setuser(i, w) int i; unsigned w; { words[i] = w; }
