/*
 * Header for object code improver
 *
 *	Several character buffers (used to store contents of registers,
 *	constants, etc) needed to be increased in size to handle the
 *	larger symbols passed thru from the compiler.
 */

#include <stdio.h>

#define	MAXCPS	32

#ifndef	CHECK
#define	CHECK(x)
#endif

#define	JBR	1
#define	CBR	2
#define	JMP	3
#define	LABEL	4
#define	DLABEL	5
#define	EROU	7
#define	JSW	9
#define	MOV	10
#define	CLR	11
#define	COM	12
#define	INC	13
#define	DEC	14
#define	NEG	15
#define	TST	16
#define	ASR	17
#define	ASL	18
#define	SXT	19
#define	CMP	20
#define	ADD	21
#define	SUB	22
#define	BIT	23
#define	BIC	24
#define	BIS	25
#define	MUL	26
#define	DIV	27
#define	ASH	28
#define	XOR	29
#define	TEXT	30
#define	DATA	31
#define	BSS	32
#define	EVEN	33
#define	MOVF	34
#define	MOVOF	35
#define	MOVFO	36
#define	ADDF	37
#define	SUBF	38
#define	DIVF	39
#define	MULF	40
#define	CLRF	41
#define	CMPF	42
#define	NEGF	43
#define	TSTF	44
#define	CFCC	45
#define	SOB	46
#define	JSR	47
#define	SWAB	48
#define	END	49

#define	JEQ	0
#define	JNE	1
#define	JLE	2
#define	JGE	3
#define	JLT	4
#define	JGT	5
#define	JLO	6
#define	JHI	7
#define	JLOS	8
#define	JHIS	9
#define	JPL	10
#define	JMI	11

#define	BYTE	100
#define	LSIZE	512

#ifdef z8001
/*
 * Z8001: instructions the PDP-11 does not have.  The byte and long forms
 * of an instruction have the subop BYTE or LONG; a conditional branch has
 * its condition there.
 */
#define	LONG	101
#define	SDL	50
#define	SLL	51
#define	SRL	52
#define	LDK	53
#define	PUSH	54
#define	POP	55
#define	CALL	56
#define	SET	57
#define	RES	58
#define	MAXITER	50		/* bound of the optimizer passes */
/* condition codes that may still be looked at, see ccsafe() */
#define	CCNONE	0
#define	CCZS	((1<<JEQ) | (1<<JNE) | (1<<JPL) | (1<<JMI))
/* longest operand that is remembered: a name of MAXCPS characters with its offset and register */
#define	MAXOP	(MAXCPS + 16)
#endif

struct node {
	char	op;
	char	subop;
	struct	node	*forw;
	struct	node	*back;
	struct	node	*ref;
	int	labno;
	char	*code;
	int	refc;
#ifdef z8001
	char	shrt;		/* branch is in range: jr instead of jp */
#endif
};

struct optab {
	char	*opstring;
	int	opcode;
} optab[];

char	line[LSIZE];
struct	node	first;
char	*curlp;
int	nbrbr;
int	nsaddr;
int	redunm;
int	iaftbr;
int	njp1;
int	nrlab;
int	nxjump;
int	ncmot;
int	nrevbr;
int	loopiv;
int	nredunj;
int	nskip;
int	ncomj;
int	nsob;
int	nrtst;
int	nlit;

int	nchange;
int	isn;
int	debug;
int	lastseg;
char	*lasta;
char	*lastr;
char	*alasta;
char	*alastr;
char	*firstr;
char	revbr[];
#ifdef z8001
/* r0-r15, rr0-rr14, rl0-rl7, rh0-rh7 */
#define	NSLOT	40
char	regs[NSLOT][MAXOP + 1];
char	conloc[MAXOP + 1];
char	conval[MAXOP + 1];
char	ccloc[MAXOP + 1];
#else
char	regs[12][MAXCPS + 1];
char	conloc[MAXCPS + 1];
char	conval[MAXCPS + 1];
char	ccloc[MAXCPS + 1];
#endif

#define	RT1	10
#define	RT2	11
#define	FREG	5
#define	NREG	5
#define	LABHS	127
#ifdef z8001
#define	OPHS	127
#else
#define	OPHS	57
#endif

struct optab *ophash[OPHS];
struct	node *nonlab();
char	*copy();
char	*sbrk();
char	*findcon();
struct	node *insertl();
struct	node *codemove();
char	*sbrk();
char	*alloc();
