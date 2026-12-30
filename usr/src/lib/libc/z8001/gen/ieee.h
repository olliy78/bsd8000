/*
 * An IEEE double (the format of the floating point instructions of the Z8001 system): sign, 11 bits of
 * exponent, 52 of mantissa; s[0] is the high word.
 */

#define	EXPBITS	0x7ff0
#define	EXPMASK	0x7ff
#define	BIAS	1022		/* exponent of a number in [0.5, 1) */

union ieee {
	double d;
	unsigned s[4];
};
