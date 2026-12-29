/*
 * C second pass -- tables: the instruction tables of ../c13.c for the
 * Z8000.  The order is the one of the PDP-11 table; the operators that are
 * library calls (UDIV ...) need no entry.
 */
#include "c1.h"

/*
 * Strings for instruction tables.
 * Not V7: Z8000 mnemonics instead of PDP-11 ones.  The names of the
 * variables are lost with the original (Annahme: z_ prefix, so that they
 * cannot collide with struct members); order, contents and padding are
 * measured from the original data (c1 data at 83B4..8470).
 * "sdal" and "jpl"/"jmi" are not referenced by any table (as in the original).
 */
char	z_ld[] = "ld";
char	z_clr[] = "clr";
char	z_cp[] = "cp";
char	z_test[] = "test";
char	z_add[] = "add";
char	z_sub[] = "sub";
char	z_inc[] = "inc";
char	z_dec[] = "dec";
char	z_mul[] = "mul";
char	z_div[] = "div";
char	z_sra[] = "sra";
char	z_sda[] = "sda";
char	z_sla[] = "sla";
char	z_sdl[] = "sdl";
char	z_srl[] = "srl";
char	z_sll[] = "sll";
char	z_one[] = "#1";
char	z_and[] = "and";
char	z_or[] = "or";
char	z_set[] = "set";
char	z_res[] = "res";
char	z_xor[] = "xor";
char	z_neg[] = "neg";
char	z_com[] = "com";
char	z_sdal[] = "sdal";
char	z_jeq[] = "jp\teq";
char	z_jne[] = "jp\tne";
char	z_jle[] = "jp\tle";
char	z_jgt[] = "jp\tgt";
char	z_jlt[] = "jp\tlt";
char	z_jge[] = "jp\tge";
char	z_jule[] = "jp\tule";
char	z_jugt[] = "jp\tugt";
char	z_jc[] = "jp\tc";
char	z_juge[] = "jp\tuge";
char	z_jpl[] = "jp\tpl";
char	z_jmi[] = "jp\tmi";
char	z_nop[] = "!nop";
char	z_jbr[] = "jp";

/*
 * Instruction tables, accessed by
 * I (first operand) or I' (second) macros.
 * BITSET ... ASBITCLR are the bit set and clear operators of rcexpr().
 */
struct instab instab[] = {
	LOAD,	z_ld,	z_test,
	ASSIGN,	z_ld,	z_clr,
	EQUAL,	z_cp,	z_test,
	NEQUAL,	z_cp,	z_test,
	LESSEQ,	z_cp,	z_test,
	LESS,	z_cp,	z_test,
	GREATEQ,	z_cp,	z_test,
	GREAT,	z_cp,	z_test,
	LESSEQP,	z_cp,	z_test,
	LESSP,	z_cp,	z_test,
	GREATQP,	z_cp,	z_test,
	GREATP,	z_cp,	z_test,
	PLUS,	z_add,	z_inc,
	ASPLUS,	z_add,	z_inc,
	MINUS,	z_sub,	z_dec,
	ASMINUS,	z_sub,	z_dec,
	INCBEF,	z_add,	z_inc,
	DECBEF,	z_sub,	z_dec,
	INCAFT,	z_add,	z_inc,
	DECAFT,	z_sub,	z_dec,
	TIMES,	z_mul,	z_mul,
	ASTIMES,	z_mul,	z_mul,
	DIVIDE,	z_div,	z_div,
	ASDIV,	z_div,	z_div,
	MOD,	z_div,	z_div,
	ASMOD,	z_div,	z_div,
	PTOI,	z_div,	z_div,
	RSHIFT,	z_sda,	z_sra,
	ASRSH,	z_sda,	z_sra,
	LSHIFT,	z_sda,	z_sla,
	ASLSH,	z_sda,	z_sla,
	ZRSH,	z_sdl,	z_srl,
	ULSH,	z_sdl,	z_sll,
	ASZRSH,	z_sdl,	z_srl,
	ASULSH,	z_sdl,	z_sll,
	AND,	z_and,	z_one,
	ASAND,	z_and,	z_one,
	OR,	z_or,	z_one,
	ASOR,	z_or,	z_one,
	BITSET,	z_set,	z_set,
	ASBITSET,	z_set,	z_set,
	BITCLR,	z_res,	z_res,
	ASBITCLR,	z_res,	z_res,
	EXOR,	z_xor,	z_xor,
	ASXOR,	z_xor,	z_xor,
	NEG,	z_neg,	z_neg,
	COMPL,	z_com,	z_com,
	0,	0,	0};

/*
 * Similar table for relationals.
 * The first string is for the positive
 * test, the second for the inverted one.
 * The '200+' entries are used in tests against 0.
 */
struct instab branchtab[] = {
	EQUAL,	z_jeq,	z_jne,
	NEQUAL,	z_jne,	z_jeq,
	LESSEQ,	z_jle,	z_jgt,
	LESS,	z_jlt,	z_jge,
	GREATEQ,	z_jge,	z_jlt,
	GREAT,	z_jgt,	z_jle,
	LESSEQP,	z_jule,	z_jugt,
	LESSP,	z_jc,	z_juge,
	GREATQP,	z_juge,	z_jc,
	GREATP,	z_jugt,	z_jule,
	200+EQUAL,	z_jeq,	z_jne,
	200+NEQUAL,	z_jne,	z_jeq,
	200+LESSEQ,	z_jle,	z_jgt,
	200+LESS,	z_jlt,	z_jge,
	200+GREATEQ,	z_jge,	z_jlt,
	200+GREAT,	z_jgt,	z_jle,
	200+LESSEQP,	z_jeq,	z_jne,
	200+LESSP,	z_nop,	z_jbr,
	200+GREATQP,	z_jbr,	z_nop,
	200+GREATP,	z_jne,	z_jeq,
	0,	0,	0 };
